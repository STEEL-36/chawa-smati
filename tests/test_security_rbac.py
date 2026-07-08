"""RBAC and workflow security tests (run: python -m pytest tests/test_security_rbac.py)."""

from __future__ import annotations

import uuid

import pytest

from database.db import OrganizationMemberRow, OrganizationRow, UserRow, get_session, init_db
from services.services import AuthService, InventoryService, SalesService, UserManagementService, _pw_hash


@pytest.fixture(autouse=True)
def _db():
    init_db()
    yield


def _seed_sales_user():
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        org = OrganizationRow(name="Test Org", slug=f"t-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="Sales",
            email=f"sales-{suffix}@test.local",
            password_hash=_pw_hash("SalesPass1!"),
            role="sales",
        )
        db.add(user)
        db.flush()
        db.add(
            OrganizationMemberRow(
                organization_id=org.id, user_id=user.id, role="sales", is_active=True
            )
        )
        db.commit()
        return f"sales-{suffix}@test.local", org.id


def test_sales_cannot_access_inventory_module():
    email, org_id = _seed_sales_user()
    auth = AuthService()
    auth.login(email, "SalesPass1!")
    auth.switch_organization(org_id)
    with pytest.raises(ValueError, match="permission"):
        InventoryService(auth).get_all()


def test_sales_cannot_approve_discounts():
    email, org_id = _seed_sales_user()
    auth = AuthService()
    auth.login(email, "SalesPass1!")
    auth.switch_organization(org_id)
    inv = InventoryService(auth)
    sales = SalesService(inv, auth)
    with pytest.raises(ValueError, match="permission"):
        sales.approve_discount_request(1, 1)


def test_sales_cannot_manage_users():
    email, org_id = _seed_sales_user()
    auth = AuthService()
    auth.login(email, "SalesPass1!")
    auth.switch_organization(org_id)
    svc = UserManagementService(auth)
    with pytest.raises(ValueError, match="permission"):
        svc.create_user("X", "x@test.local", "Xpass123!", "sales")
