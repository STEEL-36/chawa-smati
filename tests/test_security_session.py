"""Session idle timeout tests."""

from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest

from database.db import OrganizationMemberRow, OrganizationRow, UserRow, get_session
from services.services import AuthService, _pw_hash

def _seed():
    suffix = uuid.uuid4().hex[:8]
    email = f"sess-{suffix}@test.local"
    with get_session() as db:
        org = OrganizationRow(name="Sess Org", slug=f"s-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="S",
            email=email,
            password_hash=_pw_hash("SessPass1!"),
            role="admin",
        )
        db.add(user)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=user.id, role="admin", is_active=True))
        db.commit()
        return email, org.id


def test_session_expires_after_idle():
    email, org_id = _seed()
    auth = AuthService()
    auth.login(email, "SessPass1!")
    auth.switch_organization(org_id)
    import utils.session_policy as sp

    base = 1_700_000_000.0
    setattr(auth, sp._IDLE_CHECK_ATTR, base)
    with patch.object(sp.time, "time", return_value=base + sp.session_ttl_seconds() + 1):
        with pytest.raises(ValueError, match="Session expired"):
            _ = auth.current_user
