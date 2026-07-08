"""Cross-tenant isolation tests."""

from __future__ import annotations

import uuid

import pytest

from database.db import (
    ExpenseRow,
    OrganizationMemberRow,
    OrganizationRow,
    UserRow,
    get_session,
)
from services.services import AuthService, ExpenseService, ExpenseLimitService, _pw_hash


def _two_orgs():
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        org_a = OrganizationRow(name="Org A", slug=f"a-{suffix}", business_type="Other")
        org_b = OrganizationRow(name="Org B", slug=f"b-{suffix}", business_type="Other")
        db.add_all([org_a, org_b])
        db.flush()
        admin_a = UserRow(
            full_name="Admin A",
            email=f"admin-a-{suffix}@test.local",
            password_hash=_pw_hash("AdminPass1!"),
            role="admin",
        )
        db.add(admin_a)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org_a.id, user_id=admin_a.id, role="admin", is_active=True))
        exp_b = ExpenseRow(
            organization_id=org_b.id,
            title="Secret B expense",
            amount=99.0,
            category="Other",
        )
        db.add(exp_b)
        db.commit()
        return f"admin-a-{suffix}@test.local", org_a.id, exp_b.id


def test_cannot_delete_other_org_expense():
    email, org_a_id, exp_b_id = _two_orgs()
    auth = AuthService()
    auth.login(email, "AdminPass1!")
    auth.switch_organization(org_a_id)
    limits = ExpenseLimitService(auth)
    expenses = ExpenseService(limits, auth)
    with pytest.raises(ValueError, match="not found"):
        expenses.delete_expense(exp_b_id)
