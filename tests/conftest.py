"""Shared pytest fixtures."""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

# Generous rate limits for integration test suites (single TestClient IP).
os.environ.setdefault("API_RATE_MAX_PER_IP", "10000")
os.environ.setdefault("BIZTRACK_ENV", "development")

from backend.app.main import app
from database.db import OrganizationMemberRow, OrganizationRow, UserRow, get_session, init_db
from database.migrations import seed_org_defaults_session
from services.services import _pw_hash


@pytest.fixture(autouse=True)
def _fresh_db():
    from api.security_middleware import _local_hits

    _local_hits.clear()
    init_db()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def seed_admin():
    suffix = uuid.uuid4().hex[:8]
    email = f"admin-{suffix}@example.com"
    password = "AdminPass1!"
    with get_session() as db:
        org = OrganizationRow(name=f"Org {suffix}", slug=f"org-{suffix}", business_type="Retail")
        db.add(org)
        db.flush()
        seed_org_defaults_session(db, org.id)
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


def auth_headers(client: TestClient, email: str, password: str, org_id: int) -> dict[str, str]:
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
    return {"Authorization": f"Bearer {access}"}


@pytest.fixture
def admin_client(client: TestClient):
    email, password, org_id = seed_admin()
    headers = auth_headers(client, email, password, org_id)
    return client, headers, org_id
