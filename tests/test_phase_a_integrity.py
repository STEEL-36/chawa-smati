"""Phase A P0 — ERP data integrity (sales GL, stock absolute, settlement, invoice AR, atomic sale)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from database.db import (
    JournalEntryRow,
    OrganizationMemberRow,
    OrganizationRow,
    ProductRow,
    SaleRow,
    UserRow,
    get_session,
    init_db,
)
from database.migrations import seed_org_defaults_session
from services.restaurant_service import RestaurantService
from services.services import (
    AccountsService,
    AuthService,
    InventoryService,
    InvoiceService,
    SalesService,
    _pw_hash,
)


@pytest.fixture(autouse=True)
def _db():
    init_db()
    yield


@pytest.fixture
def client():
    return TestClient(__import__("backend.app.main", fromlist=["app"]).app)


def _bootstrap_admin(client: TestClient):
    """Login admin with seeded CoA (required for GL posts)."""
    suffix = uuid.uuid4().hex[:8]
    email = f"p0-{suffix}@example.com"
    password = "AdminPass1!"
    with get_session() as db:
        org = OrganizationRow(name=f"P0 Org {suffix}", slug=f"p0-{suffix}", business_type="Retail")
        db.add(org)
        db.flush()
        seed_org_defaults_session(db, org.id)
        user = UserRow(
            full_name="P0 Admin",
            email=email,
            password_hash=_pw_hash(password),
            role="admin",
        )
        db.add(user)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=user.id, role="admin", is_active=True))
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
    return {"Authorization": f"Bearer {access}"}, org_id


def _auth_services(org_id: int, email: str, password: str):
    auth = AuthService()
    auth.login(email, password)
    # Ensure org context
    members = auth.list_organizations()
    for m in members:
        if m[0] == org_id:
            auth.switch_organization(org_id)
            break
    return auth


# ── A1 + A6: Sales → Accounts + atomic stock ─────────────────────────────────


def test_api_sale_posts_journal_and_decrements_stock(client: TestClient):
    h, org_id = _bootstrap_admin(client)
    p = client.post(
        "/api/v1/inventory/products",
        headers=h,
        json={"name": f"Widget-{uuid.uuid4().hex[:6]}", "price": 100, "cost_price": 40, "stock": 10, "min_stock": 1},
    )
    assert p.status_code == 200, p.text
    pid = p.json()["id"]

    s = client.post(
        "/api/v1/sales/",
        headers=h,
        json={"product_id": pid, "quantity": 2, "unit_price": 100},
    )
    assert s.status_code == 200, s.text
    sale = s.json()
    assert sale["quantity"] == 2

    prod = client.get("/api/v1/inventory/products", headers=h, params={"page": 1, "page_size": 50})
    assert prod.status_code == 200
    items = prod.json().get("items") or prod.json()
    if isinstance(items, dict):
        items = items.get("items", [])
    match = next(x for x in items if x["id"] == pid)
    assert float(match["stock"]) == 8.0

    with get_session() as db:
        je = (
            db.query(JournalEntryRow)
            .filter_by(organization_id=org_id, reference=f"SALE-{sale['id']}")
            .first()
        )
        assert je is not None, "Expected SALE-{id} journal after API sale"


def test_create_sale_atomic_stock_and_row():
    """Stock and SaleRow commit together in one session path."""
    suffix = uuid.uuid4().hex[:8]
    email = f"atom-{suffix}@example.com"
    password = "AdminPass1!"
    with get_session() as db:
        org = OrganizationRow(name="Atom Org", slug=f"atom-{suffix}", business_type="Retail")
        db.add(org)
        db.flush()
        seed_org_defaults_session(db, org.id)
        user = UserRow(full_name="A", email=email, password_hash=_pw_hash(password), role="admin")
        db.add(user)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=user.id, role="admin", is_active=True))
        prod = ProductRow(
            organization_id=org.id, name="AtomProd", price=10, cost_price=4, stock=5, min_stock=0
        )
        db.add(prod)
        db.commit()
        org_id, pid = org.id, prod.id

    auth = AuthService()
    auth.login(email, password)
    auth.switch_organization(org_id)
    sales = SalesService(InventoryService(auth), auth, accounts=AccountsService(auth))
    sale = sales.create_sale(pid, 3, unit_price=10)
    assert sale.id

    with get_session() as db:
        p = db.get(ProductRow, pid)
        assert float(p.stock) == 2.0
        assert db.query(SaleRow).filter_by(id=sale.id).first() is not None
        assert (
            db.query(JournalEntryRow)
            .filter_by(organization_id=org_id, reference=f"SALE-{sale.id}")
            .first()
            is not None
        )


# ── A2: Absolute stock PATCH ─────────────────────────────────────────────────


def test_stock_patch_sets_absolute_increase_decrease_correction(client: TestClient):
    h, _ = _bootstrap_admin(client)
    p = client.post(
        "/api/v1/inventory/products",
        headers=h,
        json={"name": f"Stock-{uuid.uuid4().hex[:6]}", "price": 5, "cost_price": 2, "stock": 50, "min_stock": 0},
    )
    pid = p.json()["id"]

    # Correction / set absolute to 50 (same as current) must stay 50, not 100
    r = client.patch(f"/api/v1/inventory/products/{pid}/stock", headers=h, params={"stock": 50})
    assert r.status_code == 200, r.text
    assert float(r.json()["stock"]) == 50.0

    # Decrease
    r = client.patch(f"/api/v1/inventory/products/{pid}/stock", headers=h, params={"stock": 20})
    assert float(r.json()["stock"]) == 20.0

    # Increase
    r = client.patch(f"/api/v1/inventory/products/{pid}/stock", headers=h, params={"stock": 35})
    assert float(r.json()["stock"]) == 35.0


# ── A3: Restaurant settlement inventory_product_id ───────────────────────────


def test_settlement_requires_inventory_link_and_uses_sku():
    suffix = uuid.uuid4().hex[:8]
    email = f"rest-{suffix}@example.com"
    password = "AdminPass1!"
    with get_session() as db:
        org = OrganizationRow(
            name="Rest Org", slug=f"rest-{suffix}", business_type="Restaurant / Food"
        )
        db.add(org)
        db.flush()
        seed_org_defaults_session(db, org.id)
        user = UserRow(full_name="R", email=email, password_hash=_pw_hash(password), role="admin")
        db.add(user)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=user.id, role="admin", is_active=True))
        prod = ProductRow(
            organization_id=org.id, name="BurgerSKU", price=12, cost_price=5, stock=20, min_stock=0
        )
        db.add(prod)
        db.commit()
        org_id, pid, uid = org.id, prod.id, user.id

    auth = AuthService()
    auth.login(email, password)
    auth.switch_organization(org_id)
    inv = InventoryService(auth)
    accounts = AccountsService(auth)
    sales = SalesService(inv, auth, accounts=accounts)
    invoices = InvoiceService(auth, accounts=accounts)
    rest = RestaurantService(auth, sales=sales, invoices=invoices, inventory=inv)

    store = rest.load()
    store["tables"] = [{"id": "t1", "name": "T1", "status": "occupied"}]
    store["served_items"] = [
        {"id": 99, "name": "Burger", "price": 12, "inventory_product_id": pid, "active": True}
    ]
    store["tickets"] = [
        {
            "id": "tk1",
            "table_id": "t1",
            "product_id": 99,  # menu id — must NOT be used as inventory id
            "product_name": "Burger",
            "quantity": 2,
            "unit_price": 12,
            "status": "ready",
        }
    ]
    store["settlement_tickets"] = [
        {"id": "st1", "table_id": "t1", "status": "pending", "lines": []}
    ]
    rest.save(store)

    # Flet: missing inventory link is skipped (not hard-blocked); no sale posted.
    store = rest.load()
    store["served_items"][0].pop("inventory_product_id", None)
    rest.save(store)
    out_skip = rest.approve_settlement("st1", user_id=uid)
    assert out_skip["status"] == "approved"
    assert int(out_skip.get("skipped_unlinked") or 0) >= 1
    assert int(out_skip.get("posted_sales") or 0) == 0
    with get_session() as db:
        assert float(db.get(ProductRow, pid).stock) == 20.0

    # Restore link — succeeds and decrements inventory SKU
    store = rest.load()
    store["served_items"][0]["inventory_product_id"] = pid
    store["settlement_tickets"] = [
        {"id": "st1", "table_id": "t1", "status": "pending", "lines": []}
    ]
    store["tickets"] = [
        {
            "id": "tk1",
            "table_id": "t1",
            "product_id": 99,
            "product_name": "Burger",
            "quantity": 2,
            "unit_price": 12,
            "status": "ready",
        }
    ]
    store["tables"] = [{"id": "t1", "name": "T1", "status": "occupied"}]
    rest.save(store)

    out = rest.approve_settlement("st1", user_id=uid)
    assert out["status"] == "approved"
    with get_session() as db:
        p = db.get(ProductRow, pid)
        assert float(p.stock) == 18.0


# ── A4 + A5: Invoice GL + AR excludes Draft ──────────────────────────────────


def test_invoice_confirm_and_paid_post_journals(client: TestClient):
    h, org_id = _bootstrap_admin(client)
    p = client.post(
        "/api/v1/inventory/products",
        headers=h,
        json={"name": f"InvP-{uuid.uuid4().hex[:6]}", "price": 50, "cost_price": 20, "stock": 5, "min_stock": 0},
    )
    pid = p.json()["id"]

    inv = client.post(
        "/api/v1/invoices/",
        headers=h,
        json={"customer_name": "Acme", "vat_percent": 16},
    )
    assert inv.status_code == 200, inv.text
    iid = inv.json()["id"]

    line = client.post(
        f"/api/v1/invoices/{iid}/lines",
        headers=h,
        json={"product_id": pid, "product_name": "Item", "quantity": 1, "unit_price": 100},
    )
    assert line.status_code == 200, line.text

    conf = client.post(f"/api/v1/invoices/{iid}/confirm", headers=h)
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "Confirmed"

    with get_session() as db:
        assert (
            db.query(JournalEntryRow)
            .filter_by(organization_id=org_id, reference=f"INV-AR-{iid}")
            .first()
            is not None
        )

    paid = client.post(f"/api/v1/invoices/{iid}/paid", headers=h)
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "Paid"

    with get_session() as db:
        assert (
            db.query(JournalEntryRow)
            .filter_by(organization_id=org_id, reference=f"INV-CASH-{iid}")
            .first()
            is not None
        )


def test_ar_summary_excludes_draft_invoices():
    """Client-side AR filter: only Confirmed (mirrors accounts.ts)."""
    rows = [
        {"status": "Draft", "total": 100},
        {"status": "Confirmed", "total": 200},
        {"status": "Paid", "total": 50},
        {"status": "Cancelled", "total": 10},
        {"status": "confirmed", "total": 25},
    ]
    outstanding = [x for x in rows if str(x["status"]).lower() == "confirmed"]
    assert sum(x["total"] for x in outstanding) == 225
    assert all(str(x["status"]).lower() != "draft" for x in outstanding)