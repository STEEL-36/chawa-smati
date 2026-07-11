"""SaaS control plane integration tests."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_api_app
from database.db import (
    OrganizationMemberRow,
    OrganizationRow,
    PlatformUserRow,
    UserRow,
    get_session,
    init_db,
)
from services.services import _pw_hash


@pytest.fixture(autouse=True)
def _db():
    init_db()
    yield


@pytest.fixture
def client():
    return TestClient(create_api_app())


def _seed_tenant_admin():
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        org = OrganizationRow(name="Test Org", slug=f"t-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="Admin",
            email=f"admin-{suffix}@example.com",
            password_hash=_pw_hash("AdminPass1!"),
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
        return f"admin-{suffix}@example.com", org.id


def test_platform_login_and_tenant_isolation(client: TestClient):
    email, org_id = _seed_tenant_admin()
    plat = client.post(
        "/api/v1/platform/auth/login",
        json={"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
    )
    assert plat.status_code == 200, plat.text
    plat_token = plat.json()["access_token"]

    tenants = client.get(
        "/api/v1/platform/tenants",
        headers={"Authorization": f"Bearer {plat_token}"},
    )
    assert tenants.status_code == 200
    assert tenants.json()["total"] >= 1

    tenant_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "AdminPass1!"},
    )
    assert tenant_login.status_code == 200
    tenant_token = tenant_login.json()["tokens"]["access_token"]

    # Platform token rejected on tenant API
    me_bad = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {plat_token}"},
    )
    assert me_bad.status_code == 401

    me_ok = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tenant_token}"},
    )
    assert me_ok.status_code == 200

    # Tenant token rejected on platform API
    dash_bad = client.get(
        "/api/v1/platform/dashboard",
        headers={"Authorization": f"Bearer {tenant_token}"},
    )
    assert dash_bad.status_code == 401


def test_tenant_suspend_and_password_reset(client: TestClient):
    email, org_id = _seed_tenant_admin()
    plat = client.post(
        "/api/v1/platform/auth/login",
        json={"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
    )
    plat_token = plat.json()["access_token"]
    headers = {"Authorization": f"Bearer {plat_token}"}

    suspend = client.patch(
        f"/api/v1/platform/tenants/{org_id}/status",
        json={"status": "suspended"},
        headers=headers,
    )
    assert suspend.status_code == 200
    assert suspend.json()["status"] == "suspended"

    users = client.get("/api/v1/platform/users", params={"q": email.split("@")[0]}, headers=headers)
    assert users.status_code == 200
    user_id = users.json()["items"][0]["id"]

    reset = client.post(
        f"/api/v1/platform/users/{user_id}/reset-password",
        json={"new_password": "NewAdminPass1!"},
        headers=headers,
    )
    assert reset.status_code == 200

    client.patch(
        f"/api/v1/platform/tenants/{org_id}/status",
        json={"status": "active"},
        headers=headers,
    )

    login_new = client.post("/api/v1/auth/login", json={"email": email, "password": "NewAdminPass1!"})
    assert login_new.status_code == 200


def test_impersonation_read_only_blocks_mutations(client: TestClient):
    email, org_id = _seed_tenant_admin()
    plat = client.post(
        "/api/v1/platform/auth/login",
        json={"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
    )
    plat_token = plat.json()["access_token"]
    imp = client.post(
        f"/api/v1/platform/tenants/{org_id}/impersonate",
        headers={"Authorization": f"Bearer {plat_token}"},
    )
    assert imp.status_code == 200
    imp_token = imp.json()["access_token"]

    get_ok = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {imp_token}"})
    assert get_ok.status_code == 200

    post_blocked = client.post(
        "/api/v1/users",
        json={"full_name": "X", "email": "x@test.local", "password": "Xpass123!", "role": "sales"},
        headers={"Authorization": f"Bearer {imp_token}"},
    )
    assert post_blocked.status_code == 403


def test_platform_audit_logged(client: TestClient):
    plat = client.post(
        "/api/v1/platform/auth/login",
        json={"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
    )
    plat_token = plat.json()["access_token"]
    audit = client.get(
        "/api/v1/platform/audit",
        headers={"Authorization": f"Bearer {plat_token}"},
    )
    assert audit.status_code == 200
    actions = [r["action"] for r in audit.json()]
    assert "platform.login" in actions


def test_platform_refresh_token(client: TestClient):
    login = client.post(
        "/api/v1/platform/auth/login",
        json={"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
    )
    assert login.status_code == 200, login.text
    refresh = login.json()["refresh_token"]
    refreshed = client.post("/api/v1/platform/auth/refresh", json={"refresh_token": refresh})
    assert refreshed.status_code == 200, refreshed.text
    body = refreshed.json()
    assert body.get("access_token")
    assert body.get("refresh_token") == refresh

    dash = client.get(
        "/api/v1/platform/dashboard",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert dash.status_code == 200


def test_suspended_tenant_cannot_login(client: TestClient):
    email, org_id = _seed_tenant_admin()
    plat = client.post(
        "/api/v1/platform/auth/login",
        json={"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
    )
    plat_token = plat.json()["access_token"]
    headers = {"Authorization": f"Bearer {plat_token}"}

    suspend = client.patch(
        f"/api/v1/platform/tenants/{org_id}/status",
        json={"status": "suspended"},
        headers=headers,
    )
    assert suspend.status_code == 200

    login_after = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "AdminPass1!"},
    )
    assert login_after.status_code == 401
    assert "suspended" in login_after.json()["detail"].lower() or "inactive" in login_after.json()["detail"].lower()


def test_suspended_tenant_existing_token_unusable(client: TestClient):
    email, org_id = _seed_tenant_admin()
    tenant_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "AdminPass1!"},
    )
    assert tenant_login.status_code == 200
    tenant_token = tenant_login.json()["tokens"]["access_token"]

    plat = client.post(
        "/api/v1/platform/auth/login",
        json={"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
    )
    client.patch(
        f"/api/v1/platform/tenants/{org_id}/status",
        json={"status": "suspended"},
        headers={"Authorization": f"Bearer {plat.json()['access_token']}"},
    )

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tenant_token}"})
    assert me.status_code == 401

    refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": tenant_login.json()["tokens"]["refresh_token"]})
    assert refresh.status_code == 401


def test_platform_support_route(client: TestClient):
    plat = client.post(
        "/api/v1/platform/auth/login",
        json={"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
    )
    headers = {"Authorization": f"Bearer {plat.json()['access_token']}"}
    support = client.get("/api/v1/platform/support", headers=headers)
    overview = client.get("/api/v1/platform/support/overview", headers=headers)
    assert support.status_code == 200
    assert overview.status_code == 200
    assert "failed_logins" in support.json()
