"""FastAPI auth dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.app.auth.jwt import verify_token
from backend.app.auth.session import hydrate_auth
from services.services import AuthService

_bearer = HTTPBearer(auto_error=False)


async def get_current_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthService:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = verify_token(credentials.credentials, expected_type="access")
        principal = payload.get("type")
        if principal == "platform":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Platform token not valid for tenant API.",
            )
        user_id = int(payload["uid"])
        org_id = payload.get("oid")
        org_id = int(org_id) if org_id is not None else None
        return hydrate_auth(user_id=user_id, org_id=org_id)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


async def get_optional_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthService | None:
    if not credentials or not credentials.credentials:
        return None
    try:
        payload = verify_token(credentials.credentials, expected_type="access")
        if payload.get("type") == "platform":
            return None
        return hydrate_auth(user_id=int(payload["uid"]), org_id=payload.get("oid"))
    except (ValueError, KeyError, TypeError):
        return None


def require_module(module: str):
    async def _dep(auth: Annotated[AuthService, Depends(get_current_auth)]) -> AuthService:
        from utils.security import require_module_access

        try:
            require_module_access(auth, module)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return auth

    return _dep
