"""MFA enrollment and login tests."""

from __future__ import annotations

import uuid

import pytest

from database.db import OrganizationMemberRow, OrganizationRow, UserRow, get_session
from services.services import AuthService, _pw_hash
from utils.mfa import generate_totp_secret, verify_totp


def _seed_user():
    suffix = uuid.uuid4().hex[:8]
    email = f"mfa-{suffix}@test.local"
    with get_session() as db:
        org = OrganizationRow(name="MFA Org", slug=f"mfa-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="MFA User",
            email=email,
            password_hash=_pw_hash("MfaPass1!"),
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
        return email, org.id, user.id


def test_mfa_enrollment_flow():
    email, org_id, _uid = _seed_user()
    auth = AuthService()
    auth.login(email, "MfaPass1!")
    auth.switch_organization(org_id)
    data = auth.begin_mfa_enrollment()
    secret = data["secret"]
    code = None
    from utils.mfa import _totp_at
    import time

    step = int(time.time()) // 30
    code = _totp_at(secret, step, 6)
    auth.complete_mfa_enrollment(code)
    assert auth.mfa_status()["enabled"] is True


def test_login_requires_mfa_code_when_enabled():
    email, org_id, uid = _seed_user()
    secret = generate_totp_secret()
    with get_session() as db:
        row = db.get(UserRow, uid)
        row.mfa_secret = secret
        row.mfa_enabled = True
        db.commit()
    auth = AuthService()
    with pytest.raises(ValueError, match="MFA code required"):
        auth.login(email, "MfaPass1!")
    import time
    from utils.mfa import _totp_at

    code = _totp_at(secret, int(time.time()) // 30, 6)
    user = auth.login(email, "MfaPass1!", mfa_code=code)
    assert user.email == email
