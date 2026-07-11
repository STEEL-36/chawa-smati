"""Auth API tests — login, refresh, password reset."""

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


def _seed_user():
    suffix = uuid.uuid4().hex[:8]
    email = f"auth-{suffix}@example.com"
    password = "SecurePass1!"
    with get_session() as db:
        org = OrganizationRow(name="Auth Org", slug=f"auth-{suffix}", business_type="Retail")
        db.add(org)
        db.flush()
        user = UserRow(full_name="Auth User", email=email, password_hash=_pw_hash(password), role="admin")
        db.add(user)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=user.id, role="admin", is_active=True))
        db.commit()
        return email, password, org.id


def test_login_refresh_logout(client: TestClient):
    email, password, org_id = _seed_user()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    tokens = login.json()["tokens"]
    client.post("/api/v1/auth/switch-organization", json={"organization_id": org_id}, headers={"Authorization": f"Bearer {tokens['access_token']}"})
    refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 200
    access = refresh.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    logout = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access}"})
    assert logout.status_code == 200


def test_forgot_and_reset_password(client: TestClient):
    email, password, _org_id = _seed_user()
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    body = forgot.json()
    assert "reset_token" in body and body["reset_token"]
    new_password = "NewSecure1!"
    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": body["reset_token"], "password": new_password, "confirm": new_password},
    )
    assert reset.status_code == 200, reset.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": new_password})
    assert login.status_code == 200
