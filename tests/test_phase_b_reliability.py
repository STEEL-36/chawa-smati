"""Phase B — rollback safety, accounting consistency, tenant isolation hardening."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from database.db import (
    InvoiceRow,
    JournalEntryRow,
    OrganizationMemberRow,
    OrganizationRow,
    ProductRow,
    ReportRunRow,
    SaleRow,
    UserRow,
    get_session,
)
from database.migrations import seed_org_defaults_session
from services.services import (
    AccountsService,
    AuthService,
    InventoryService,
    InvoiceService,
    SalesService,
    _pw_hash,
)


@pytest.fixture
def client():
    return TestClient(__import__("backend.app.main", fromlist=["app"]).app)


def _bootstrap_admin(client: TestClient, *, business_type: str = "Retail"):
    suffix = uuid.uuid4().hex[:8]
    email = f"pb-{suffix}@example.com"
    password = "AdminPass1!"
    with get_session() as db:
        org = OrganizationRow(
            name=f"PB Org {suffix}", slug=f"pb-{suffix}", business_type=business_type
        )
        db.add(org)
        db.flush()
        seed_org_defaults_session(db, org.id)
        user = UserRow(
            full_name="PB Admin",
            email=email,
            password_hash=_pw_hash(password),
            role="admin",
        )
        db.add(user)
        db.flush()
        db.add(
            OrganizationMemberRow(
                organization_id=org.id, user_id=user.id, role="admin", is_active=True
            )
        )
        db.commit()
        org_id = org.id
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    tokens = r.json()["tokens"]
    client.post(
        "/api/v1/auth/switch-organization",
        json={"organization_id": org_id},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    access = r2.json().get("access_token", tokens["access_token"])
    return {"Authorization": f"Bearer {access}"}, org_id, email, password


def _auth_for(email: str, password: str, org_id: int) -> AuthService:
    auth = AuthService()
    auth.login(email, password)
    auth.switch_organization(org_id)
    return auth


def _make_product(client: TestClient, headers: dict, stock: int = 10) -> int:
    p = client.post(
        "/api/v1/inventory/products",
        headers=headers,
        json={
            "name": f"PB-Prod-{uuid.uuid4().hex[:6]}",
            "price": 100,
            "cost_price": 40,
            "stock": stock,
            "min_stock": 1,
        },
    )
    assert p.status_code == 200, p.text
    return p.json()["id"]


# ── Rollback: stock deduction failure ─────────────────────────────────────────


def test_sale_stock_failure_no_sale_row_and_stock_unchanged(client: TestClient):
    headers, org_id, email, password = _bootstrap_admin(client)
    pid = _make_product(client, headers, stock=5)
    auth = _auth_for(email, password, org_id)
    inv = InventoryService(auth)
    sales = SalesService(inv, auth, accounts=AccountsService(auth))

    with pytest.raises(ValueError, match="Insufficient stock"):
        sales.create_sale(pid, 99)

    with get_session() as db:
        prod = db.get(ProductRow, pid)
        assert prod is not None and prod.stock == 5
        assert (
            db.query(SaleRow).filter_by(organization_id=org_id, product_id=pid).count()
            == 0
        )


# ── Rollback: journal creation failure compensates sale ───────────────────────


def test_sale_journal_failure_compensates_sale_and_stock(client: TestClient):
    headers, org_id, email, password = _bootstrap_admin(client)
    pid = _make_product(client, headers, stock=10)
    auth = _auth_for(email, password, org_id)
    inv = InventoryService(auth)
    accounts = AccountsService(auth)
    sales = SalesService(inv, auth, accounts=accounts)

    with patch.object(AccountsService, "post_sale_journal", return_value=False):
        with pytest.raises(ValueError, match="ledger"):
            sales.create_sale(pid, 2)

    with get_session() as db:
        prod = db.get(ProductRow, pid)
        assert prod is not None and prod.stock == 10
        assert (
            db.query(SaleRow).filter_by(organization_id=org_id, product_id=pid).count()
            == 0
        )
        assert (
            db.query(JournalEntryRow)
            .filter(
                JournalEntryRow.organization_id == org_id,
                JournalEntryRow.reference.like("SALE-%"),
            )
            .count()
            == 0
        )


def test_sale_success_creates_journal_no_orphan(client: TestClient):
    headers, org_id, email, password = _bootstrap_admin(client)
    pid = _make_product(client, headers, stock=10)
    auth = _auth_for(email, password, org_id)
    inv = InventoryService(auth)
    sales = SalesService(inv, auth, accounts=AccountsService(auth))
    sale = sales.create_sale(pid, 3)
    assert sale.id

    with get_session() as db:
        assert db.get(ProductRow, pid).stock == 7
        assert db.get(SaleRow, sale.id) is not None
        je = (
            db.query(JournalEntryRow)
            .filter_by(organization_id=org_id, reference=f"SALE-{sale.id}")
            .first()
        )
        assert je is not None


# ── Invoice accounting rollback ───────────────────────────────────────────────


def test_invoice_confirm_journal_failure_reverts_to_draft(client: TestClient):
    headers, org_id, email, password = _bootstrap_admin(client)
    pid = _make_product(client, headers, stock=20)
    inv_r = client.post(
        "/api/v1/invoices",
        headers=headers,
        json={"customer_name": "Cust A", "vat_percent": 0, "discount_percent": 0},
    )
    assert inv_r.status_code == 200, inv_r.text
    iid = inv_r.json()["id"]
    line = client.post(
        f"/api/v1/invoices/{iid}/lines",
        headers=headers,
        json={"product_id": pid, "quantity": 1, "unit_price": 50, "product_name": "Item"},
    )
    assert line.status_code == 200, line.text

    auth = _auth_for(email, password, org_id)
    invoices = InvoiceService(auth, accounts=AccountsService(auth))

    with patch.object(AccountsService, "post_invoice_confirm_journal", return_value=False):
        with pytest.raises(ValueError, match="AR journal"):
            invoices.confirm(iid)

    with get_session() as db:
        row = db.get(InvoiceRow, iid)
        assert row is not None and row.status == "Draft"
        assert (
            db.query(JournalEntryRow)
            .filter_by(organization_id=org_id, reference=f"INV-AR-{iid}")
            .count()
            == 0
        )


def test_invoice_paid_journal_failure_reverts_to_confirmed(client: TestClient):
    headers, org_id, email, password = _bootstrap_admin(client)
    pid = _make_product(client, headers, stock=20)
    inv_r = client.post(
        "/api/v1/invoices",
        headers=headers,
        json={"customer_name": "Cust B", "vat_percent": 0, "discount_percent": 0},
    )
    iid = inv_r.json()["id"]
    client.post(
        f"/api/v1/invoices/{iid}/lines",
        headers=headers,
        json={"product_id": pid, "quantity": 1, "unit_price": 80, "product_name": "Item"},
    )
    conf = client.post(f"/api/v1/invoices/{iid}/confirm", headers=headers)
    assert conf.status_code == 200, conf.text

    auth = _auth_for(email, password, org_id)
    invoices = InvoiceService(auth, accounts=AccountsService(auth))

    with patch.object(AccountsService, "post_invoice_paid_journal", return_value=False):
        with pytest.raises(ValueError, match="cash journal"):
            invoices.mark_paid(iid)

    with get_session() as db:
        row = db.get(InvoiceRow, iid)
        assert row is not None and row.status == "Confirmed"
        assert (
            db.query(JournalEntryRow)
            .filter_by(organization_id=org_id, reference=f"INV-CASH-{iid}")
            .count()
            == 0
        )


# ── Tenant isolation ──────────────────────────────────────────────────────────


def _two_tenant_admins(client: TestClient):
    a_headers, a_org, a_email, a_pw = _bootstrap_admin(client)
    b_headers, b_org, b_email, b_pw = _bootstrap_admin(client)
    return (
        SimpleNamespace(headers=a_headers, org_id=a_org, email=a_email, password=a_pw),
        SimpleNamespace(headers=b_headers, org_id=b_org, email=b_email, password=b_pw),
    )


def test_tenant_a_cannot_get_tenant_b_invoice(client: TestClient):
    a, b = _two_tenant_admins(client)
    pid = _make_product(client, b.headers)
    created = client.post(
        "/api/v1/invoices",
        headers=b.headers,
        json={"customer_name": "Secret B Customer", "vat_percent": 0},
    )
    assert created.status_code == 200, created.text
    iid = created.json()["id"]
    client.post(
        f"/api/v1/invoices/{iid}/lines",
        headers=b.headers,
        json={"product_id": pid, "quantity": 1, "unit_price": 10, "product_name": "X"},
    )

    leaked = client.get(f"/api/v1/invoices/{iid}", headers=a.headers)
    assert leaked.status_code in (400, 404), leaked.text
    listed = client.get("/api/v1/invoices", headers=a.headers)
    assert listed.status_code == 200
    ids = [item["id"] for item in listed.json().get("items", [])]
    assert iid not in ids


def test_tenant_a_cannot_see_tenant_b_journals(client: TestClient):
    a, b = _two_tenant_admins(client)
    # Create a sale on B so a SALE-* journal exists
    pid = _make_product(client, b.headers, stock=5)
    sale = client.post(
        "/api/v1/sales/",
        headers=b.headers,
        json={"product_id": pid, "quantity": 1},
    )
    assert sale.status_code == 200, sale.text
    sale_id = sale.json()["id"]
    ref = f"SALE-{sale_id}"

    journals_a = client.get("/api/v1/accounts/journals", headers=a.headers)
    assert journals_a.status_code == 200, journals_a.text
    refs = [j.get("reference") for j in journals_a.json()]
    assert ref not in refs

    journals_b = client.get("/api/v1/accounts/journals", headers=b.headers)
    refs_b = [j.get("reference") for j in journals_b.json()]
    assert ref in refs_b


def test_tenant_a_cannot_access_tenant_b_report_run(client: TestClient):
    a, b = _two_tenant_admins(client)
    with get_session() as db:
        run = ReportRunRow(
            organization_id=b.org_id,
            run_uuid=uuid.uuid4().hex,
            report_family="sales",
            report_type="summary",
            report_name="B Secret Report",
            export_format="csv",
            row_count=1,
            file_name="b.csv",
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        run_id = run.id

    leaked = client.get(f"/api/v1/reports/runs/{run_id}/export", headers=a.headers)
    assert leaked.status_code == 404, leaked.text

    runs_a = client.get("/api/v1/reports/runs", headers=a.headers)
    assert runs_a.status_code == 200, runs_a.text
    assert all(r.get("id") != run_id for r in runs_a.json())


def test_tenant_a_cannot_see_tenant_b_crm_customers(client: TestClient):
    a, b = _two_tenant_admins(client)
    created = client.post(
        "/api/v1/crm/contacts",
        headers=b.headers,
        json={"name": "Tenant B Only Contact", "company": "B Corp", "email": "b@x.test"},
    )
    assert created.status_code == 200, created.text

    crm_a = client.get("/api/v1/crm", headers=a.headers)
    assert crm_a.status_code == 200, crm_a.text
    names = [c.get("name") for c in crm_a.json().get("contacts", [])]
    assert "Tenant B Only Contact" not in names

    crm_b = client.get("/api/v1/crm", headers=b.headers)
    names_b = [c.get("name") for c in crm_b.json().get("contacts", [])]
    assert "Tenant B Only Contact" in names_b
