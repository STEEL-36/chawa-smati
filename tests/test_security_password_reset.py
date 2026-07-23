"""Password reset token security tests."""

from __future__ import annotations

import unittest
import uuid

from database.db import UserRow, get_session
from services.services import _pw_hash
from backend.app.auth.password_reset import (
    create_password_reset_token,
    verify_password_reset_token,
    apply_password_reset,
)


def _seed_user():
    from database.db import init_db
    init_db()
    suffix = uuid.uuid4().hex[:8]
    email = f"reset-{suffix}@test.local"
    with get_session() as db:
        user = UserRow(
            full_name="Reset User",
            email=email,
            password_hash=_pw_hash("ResetPass1!"),
            role="sales",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id, email


class PasswordResetSecurityTests(unittest.TestCase):
    def test_password_reset_token_single_use(self):
        user_id, email = _seed_user()
        
        # 1. Generate reset token
        token = create_password_reset_token(user_id=user_id, email=email)
        
        # 2. Verify token works the first time
        payload = verify_password_reset_token(token)
        self.assertEqual(payload["uid"], user_id)
        self.assertEqual(payload["sub"], email)
        
        # 3. Apply password reset
        apply_password_reset(user_id, "NewSecurePass2!")
        
        # 4. Attempt to verify same token again - must be rejected
        with self.assertRaises(ValueError) as ctx:
            verify_password_reset_token(token)
        self.assertIn("already been used", str(ctx.exception))


