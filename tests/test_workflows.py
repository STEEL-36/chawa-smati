"""Full module workflow integration tests."""

from __future__ import annotations

from tests.conftest import admin_client, auth_headers, seed_admin


def test_inventory_product_lifecycle(admin_client):
    client, headers, _ = admin_client
    create = client.post(
        "/api/v1/inventory/products",
        json={"name": "Widget A", "price": 1000, "stock": 50, "min_stock": 5},
        headers=headers,
    )
    assert create.status_code == 200, create.text
    pid = create.json()["id"]
    listing = client.get("/api/v1/inventory/products", headers=headers)
    assert listing.status_code == 200
    assert any(p["id"] == pid for p in listing.json().get("items", []))
    stock = client.patch(f"/api/v1/inventory/products/{pid}/stock?stock=40", headers=headers)
    assert stock.status_code == 200


def test_sales_record(admin_client):
    client, headers, _ = admin_client
    prod = client.post(
        "/api/v1/inventory/products",
        json={"name": "Sale Item", "price": 500, "stock": 10, "min_stock": 1},
        headers=headers,
    )
    assert prod.status_code == 200
    pid = prod.json()["id"]
    sale = client.post(
        "/api/v1/sales/",
        json={"product_id": pid, "quantity": 2},
        headers=headers,
    )
    assert sale.status_code == 200, sale.text
    sales = client.get("/api/v1/sales/", headers=headers)
    assert sales.status_code == 200
    assert len(sales.json().get("items", [])) >= 1


def test_expense_record(admin_client):
    client, headers, _ = admin_client
    r = client.post(
        "/api/v1/expenses/",
        json={"title": "Office supplies", "amount": 25000, "category": "Other"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    totals = client.get("/api/v1/expenses/totals", headers=headers)
    assert totals.status_code == 200


def test_invoice_create(admin_client):
    client, headers, _ = admin_client
    prod = client.post(
        "/api/v1/inventory/products",
        json={"name": "Invoice Item", "price": 100000, "stock": 5, "min_stock": 0},
        headers=headers,
    )
    assert prod.status_code == 200
    pid = prod.json()["id"]
    inv = client.post(
        "/api/v1/invoices/",
        json={"customer_name": "Acme Ltd", "customer_email": "billing@acme.example.com"},
        headers=headers,
    )
    assert inv.status_code == 200, inv.text
    inv_id = inv.json()["id"]
    line = client.post(
        f"/api/v1/invoices/{inv_id}/lines",
        json={"product_id": pid, "product_name": "Consulting", "quantity": 1, "unit_price": 100000, "description": "Consulting"},
        headers=headers,
    )
    assert line.status_code == 200, line.text
    listing = client.get("/api/v1/invoices/", headers=headers)
    assert listing.status_code == 200


def test_crm_contact(admin_client):
    client, headers, _ = admin_client
    store = client.get("/api/v1/crm", headers=headers)
    assert store.status_code == 200
    r = client.post(
        "/api/v1/crm/contacts",
        json={"name": "Jane Doe", "company": "Acme", "email": "jane@acme.example.com", "phone": "+255700000000"},
        headers=headers,
    )
    assert r.status_code == 200, r.text


def test_hr_employee(admin_client):
    client, headers, _ = admin_client
    r = client.post(
        "/api/v1/hr/employees",
        json={
            "first_name": "John",
            "last_name": "Worker",
            "email": "john.worker@example.com",
            "job_title": "Clerk",
            "salary": 500000,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    emps = client.get("/api/v1/hr/employees", headers=headers)
    assert emps.status_code == 200


def test_users_list(admin_client):
    client, headers, _ = admin_client
    r = client.get("/api/v1/users/", headers=headers)
    assert r.status_code == 200


def test_settings_branding(admin_client):
    client, headers, _ = admin_client
    r = client.get("/api/v1/settings/branding", headers=headers)
    assert r.status_code == 200


def test_documents_list(admin_client):
    client, headers, _ = admin_client
    r = client.get("/api/v1/documents/staff", headers=headers)
    assert r.status_code == 200


def test_dashboard_summary(admin_client):
    client, headers, _ = admin_client
    r = client.get("/api/v1/dashboard/summary", headers=headers)
    assert r.status_code == 200
    assert "revenue" in r.json()


def test_report_exports(admin_client):
    client, headers, _ = admin_client
    gen = client.post(
        "/api/v1/reports/generate",
        json={"family": "sales", "report_type": "summary", "export_format": "excel"},
        headers=headers,
    )
    assert gen.status_code == 200
    run_id = gen.json()["run_id"]
    for fmt, ctype in [("csv", "text/csv"), ("xlsx", "spreadsheetml"), ("pdf", "pdf")]:
        exp = client.get(f"/api/v1/reports/runs/{run_id}/export", params={"format": fmt}, headers=headers)
        assert exp.status_code == 200, f"{fmt}: {exp.text[:200]}"
        assert ctype in exp.headers.get("content-type", "")


def test_mfa_enroll_flow(admin_client):
    client, headers, _ = admin_client
    status = client.get("/api/v1/auth/mfa/status", headers=headers)
    assert status.status_code == 200
    enroll = client.post("/api/v1/auth/mfa/enroll", headers=headers)
    assert enroll.status_code == 200
    assert enroll.json().get("secret")


def test_tenant_isolation(admin_client):
    client, headers_a, org_a = admin_client
    email_b, password_b, org_b = seed_admin()
    headers_b = auth_headers(client, email_b, password_b, org_b)

    client.post(
        "/api/v1/inventory/products",
        json={"name": "Org A Only", "price": 100, "stock": 1, "min_stock": 0},
        headers=headers_a,
    )
    listing_b = client.get("/api/v1/inventory/products", headers=headers_b)
    assert listing_b.status_code == 200
    names_b = [p["name"] for p in listing_b.json().get("items", [])]
    assert "Org A Only" not in names_b
