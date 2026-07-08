"""Business workflow authorization tests."""

from __future__ import annotations

import uuid
from datetime import date

import pytest

from database.db import (
    EmployeeRow,
    ExpenseClaimRow,
    LeaveRequestRow,
    LeaveTypeRow,
    OrganizationMemberRow,
    OrganizationRow,
    UserRow,
    get_session,
)
from services.services import AuthService, HRService, _pw_hash


def _hr_setup():
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        org = OrganizationRow(name="HR Org", slug=f"hr-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        sales = UserRow(
            full_name="Sales",
            email=f"sales-hr-{suffix}@test.local",
            password_hash=_pw_hash("SalesPass1!"),
            role="sales",
        )
        db.add(sales)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=sales.id, role="sales", is_active=True))
        emp = EmployeeRow(
            organization_id=org.id,
            first_name="E",
            last_name="One",
            email=f"emp-{suffix}@test.local",
            status="active",
        )
        lt = LeaveTypeRow(organization_id=org.id, name="Annual", days_per_year=20)
        db.add_all([emp, lt])
        db.flush()
        leave = LeaveRequestRow(
            organization_id=org.id,
            employee_id=emp.id,
            leave_type_id=lt.id,
            start_date=date.today(),
            end_date=date.today(),
            days=1,
            status="pending",
        )
        claim = ExpenseClaimRow(
            organization_id=org.id,
            employee_id=emp.id,
            title="Trip",
            amount=50.0,
            category="Transport",
            date=date.today(),
            status="draft",
        )
        db.add_all([leave, claim])
        db.commit()
        return f"sales-hr-{suffix}@test.local", org.id, leave.id, claim.id, sales.id


def test_sales_cannot_approve_leave():
    email, org_id, leave_id, _cid, uid = _hr_setup()
    auth = AuthService()
    auth.login(email, "SalesPass1!")
    auth.switch_organization(org_id)
    hr = HRService(auth)
    with pytest.raises(ValueError, match="permission"):
        hr.approve_leave(leave_id, uid)


def test_sales_cannot_approve_claim():
    email, org_id, _lid, claim_id, uid = _hr_setup()
    auth = AuthService()
    auth.login(email, "SalesPass1!")
    auth.switch_organization(org_id)
    hr = HRService(auth)
    with pytest.raises(ValueError, match="permission"):
        hr.approve_claim(claim_id, uid)
