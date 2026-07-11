"""API integration tests — FastAPI TestClient E2E."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from database.db import OrganizationMemberRow, OrganizationRow, UserRow, get_session, init_db
from services.services import _pw_hash


@pytest.fixture(autouse=True)
def _db():
    init_db()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def _seed_admin():
    suffix = uuid.uuid4().hex[:8]
    email = f"admin-{suffix}@example.com"
    password = "AdminPass1!"
    with get_session() as db:
        org = OrganizationRow(name="E2E Org", slug=f"e2e-{suffix}", business_type="Restaurant / Food")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="Admin User",
            email=email,
            password_hash=_pw_hash(password),
            role="admin",
        )
        db.add(user)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=user.id, role="admin", is_active=True))
        db.commit()
        return email, password, org.id


def _auth_headers(client: TestClient, email: str, password: str, org_id: int) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    token = r.json()["tokens"]["access_token"]
    client.post("/api/v1/auth/switch-organization", json={"organization_id": org_id}, headers={"Authorization": f"Bearer {token}"})
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": r.json()["tokens"]["refresh_token"]})
    access = r2.json().get("access_token", token)
    return {"Authorization": f"Bearer {access}"}


def test_health(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_auth_me_includes_modules(client: TestClient):
    email, password, org_id = _seed_admin()
    headers = _auth_headers(client, email, password, org_id)
    r = client.get("/api/v1/auth/me", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert "dashboard" in body.get("allowed_modules", [])
    assert body.get("role") == "admin"


def test_restaurant_table_and_metrics(client: TestClient):
    email, password, org_id = _seed_admin()
    headers = _auth_headers(client, email, password, org_id)
    r = client.post("/api/v1/restaurant/tables", json={"name": "Table 1", "seats": 4, "zone": "Main"}, headers=headers)
    assert r.status_code == 200, r.text
    table_id = r.json()["id"]
    m = client.get("/api/v1/restaurant/metrics", headers=headers)
    assert m.status_code == 200
    store = client.get("/api/v1/restaurant", headers=headers)
    assert store.status_code == 200
    assert any(t["id"] == table_id for t in store.json().get("tables", []))


def test_accounts_chart_and_bill(client: TestClient):
    email, password, org_id = _seed_admin()
    headers = _auth_headers(client, email, password, org_id)
    r = client.post(
        "/api/v1/accounts/chart",
        json={"code": "9999", "name": "Test Cash", "account_type": "asset", "currency": "TZS"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    bill = client.post(
        "/api/v1/accounts/bills",
        json={"bill_number": "B-001", "vendor_name": "Vendor Co", "amount": 50000},
        headers=headers,
    )
    assert bill.status_code == 200, bill.text
    bills = client.get("/api/v1/accounts/bills", headers=headers)
    assert bills.status_code == 200
    assert len(bills.json()) >= 1


def test_reports_generate(client: TestClient):
    email, password, org_id = _seed_admin()
    headers = _auth_headers(client, email, password, org_id)
    r = client.post("/api/v1/reports/generate", json={"family": "sales", "report_type": "summary"}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json().get("run_id")
    runs = client.get("/api/v1/reports/runs", headers=headers)
    assert runs.status_code == 200
    assert len(runs.json()) >= 1
