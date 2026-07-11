"""Module API smoke tests."""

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


def _headers(client: TestClient) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"mod-{suffix}@example.com"
    password = "ModPass1!"
    with get_session() as db:
        org = OrganizationRow(name="Mod Org", slug=f"mod-{suffix}", business_type="Retail")
        db.add(org)
        db.flush()
        user = UserRow(full_name="Mod User", email=email, password_hash=_pw_hash(password), role="admin")
        db.add(user)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=user.id, role="admin", is_active=True))
        db.commit()
        org_id = org.id
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = r.json()["tokens"]["access_token"]
    client.post("/api/v1/auth/switch-organization", json={"organization_id": org_id}, headers={"Authorization": f"Bearer {token}"})
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": r.json()["tokens"]["refresh_token"]})
    access = r2.json().get("access_token", token)
    return {"Authorization": f"Bearer {access}"}


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dashboard/summary",
        "/api/v1/inventory/products",
        "/api/v1/sales/",
        "/api/v1/expenses/",
        "/api/v1/invoices/",
        "/api/v1/accounts/chart",
        "/api/v1/hr/employees",
        "/api/v1/users/",
        "/api/v1/documents/staff",
        "/api/v1/claims/mine",
        "/api/v1/settings/branding",
        "/api/v1/crm",
        "/api/v1/restaurant/",
        "/api/v1/reports/runs",
    ],
)
def test_module_list_endpoints(client: TestClient, path: str):
    h = _headers(client)
    r = client.get(path, headers=h)
    assert r.status_code in (200, 404), f"{path}: {r.status_code} {r.text[:200]}"
