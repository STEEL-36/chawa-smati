"""Platform auth dependencies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.app.platform.jwt import verify_platform_token
from database.db import PlatformSessionRow, PlatformUserRow, get_session

_bearer = HTTPBearer(auto_error=False)

PLATFORM_ROLES = frozenset({"platform_owner", "platform_support", "platform_billing"})


@dataclass
class PlatformAuth:
    user: PlatformUserRow
    session_jti: str | None = None


async def get_current_platform_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> PlatformAuth:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = verify_platform_token(credentials.credentials, expected_kind="access")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    user_id = int(payload["platform_user_id"])
    jti = payload.get("jti")

    with get_session() as db:
        user = db.get(PlatformUserRow, user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive.")
        if jti:
            session = (
                db.query(PlatformSessionRow)
                .filter_by(platform_user_id=user_id, access_jti=jti)
                .order_by(PlatformSessionRow.id.desc())
                .first()
            )
            if session and session.revoked_at is not None:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked.")
    return PlatformAuth(user=user, session_jti=jti)


def require_platform_roles(*roles: str):
    async def _dep(auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)]) -> PlatformAuth:
        if auth.user.platform_role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient platform permissions.")
        return auth

    return _dep
