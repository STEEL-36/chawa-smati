"""Hydrate legacy AuthService from JWT claims (preserves all business logic)."""

from __future__ import annotations

from backend.app.core.paths import ROOT  # noqa: F401

from database.db import OrganizationMemberRow, OrganizationRow, UserRow, get_session
from database.tenant_context import clear_tenant_org_id, set_tenant_org_id
from services.services import AuthService, _profile_from_org, _u_from_row
from utils.session_policy import touch_session


def hydrate_auth(*, user_id: int, org_id: int | None) -> AuthService:
    auth = AuthService()
    with get_session() as db:
        row = db.get(UserRow, user_id)
        if not row or not row.is_active:
            raise ValueError("User not found or inactive.")
        if org_id is None:
            auth._user = _u_from_row(row, row.role or "sales")
            auth._profile = None
            auth._organization_id = None
            clear_tenant_org_id()
        else:
            member = (
                db.query(OrganizationMemberRow)
                .filter_by(user_id=user_id, organization_id=org_id, is_active=True)
                .first()
            )
            if not member:
                raise ValueError("Not a member of this workspace.")
            org = db.get(OrganizationRow, org_id)
            if not org or not org.is_active:
                raise ValueError("Workspace not found or inactive.")
            auth._organization_id = org_id
            auth._user = _u_from_row(row, member.role)
            auth._profile = _profile_from_org(org, row.id)
            set_tenant_org_id(org_id)
    touch_session(auth)
    return auth
