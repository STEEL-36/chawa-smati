"""MFA enrollment and login tests."""

from __future__ import annotations

import uuid

import unittest

from database.db import OrganizationMemberRow, OrganizationRow, UserRow, get_session
from services.services import AuthService, _pw_hash
from utils.mfa import generate_totp_secret, verify_totp


def _seed_user():
    from database.db import init_db
    init_db()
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


class MfaSecurityTests(unittest.TestCase):
    def test_mfa_enrollment_flow(self):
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
        self.assertTrue(auth.mfa_status()["enabled"])

    def test_mfa_enrollment_flow_stateless(self):
        email, org_id, _uid = _seed_user()
        auth1 = AuthService()
        auth1.login(email, "MfaPass1!")
        auth1.switch_organization(org_id)
        data = auth1.begin_mfa_enrollment()
        secret = data["secret"]
        
        # Simulate stateless boundary (new instance)
        auth2 = AuthService()
        auth2.login(email, "MfaPass1!")
        auth2.switch_organization(org_id)
        
        from utils.mfa import _totp_at
        import time
        step = int(time.time()) // 30
        code = _totp_at(secret, step, 6)
        
        auth2.complete_mfa_enrollment(code)
        
        # Check status on a third new instance: login should require MFA now
        auth3 = AuthService()
        with self.assertRaises(ValueError) as ctx:
            auth3.login(email, "MfaPass1!")
        self.assertIn("MFA code required", str(ctx.exception))


    def test_login_requires_mfa_code_when_enabled(self):
        email, org_id, uid = _seed_user()
        secret = generate_totp_secret()
        with get_session() as db:
            row = db.get(UserRow, uid)
            row.mfa_secret = secret
            row.mfa_enabled = True
            db.commit()
        auth = AuthService()
        with self.assertRaises(ValueError):
            auth.login(email, "MfaPass1!")
        import time
        from utils.mfa import _totp_at

        code = _totp_at(secret, int(time.time()) // 30, 6)
        user = auth.login(email, "MfaPass1!", mfa_code=code)
        self.assertEqual(user.email, email)


