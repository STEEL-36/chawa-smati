"""JWT access and refresh tokens — tenant ERP (backward compatible)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt

from backend.app.core.config import get_settings


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _token_kind(payload: dict[str, Any]) -> str | None:
    """Resolve access vs refresh from legacy or new claim layout."""
    principal = payload.get("type")
    if principal in ("platform", "tenant"):
        return payload.get("token_kind")
    # Legacy tokens used type=access|refresh
    if principal in ("access", "refresh"):
        return principal
    return payload.get("token_kind") or payload.get("type")


def create_access_token(*, sub: str, user_id: int, org_id: int | None, role: str) -> str:
    settings = get_settings()
    expire = _now() + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": sub,
        "uid": user_id,
        "oid": org_id,
        "user_id": user_id,
        "organization_id": org_id,
        "role": role,
        "type": "tenant",
        "token_kind": "access",
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_refresh_token(*, sub: str, user_id: int, org_id: int | None) -> str:
    settings = get_settings()
    expire = _now() + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": sub,
        "uid": user_id,
        "oid": org_id,
        "user_id": user_id,
        "organization_id": org_id,
        "type": "tenant",
        "token_kind": "refresh",
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_impersonation_access_token(
    *,
    sub: str,
    user_id: int,
    org_id: int,
    role: str,
    platform_user_id: int,
    read_only: bool = True,
) -> str:
    settings = get_settings()
    expire = _now() + timedelta(minutes=30)
    payload = {
        "sub": sub,
        "uid": user_id,
        "oid": org_id,
        "user_id": user_id,
        "organization_id": org_id,
        "role": role,
        "type": "tenant",
        "token_kind": "access",
        "impersonation": True,
        "impersonation_read_only": read_only,
        "impersonation_by": platform_user_id,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def verify_token(token: str, *, expected_type: str) -> dict[str, Any]:
    try:
        payload = decode_token(token)
    except JWTError as exc:
        raise ValueError("Invalid or expired token.") from exc
    kind = _token_kind(payload)
    if kind != expected_type:
        raise ValueError("Invalid token type.")
    return payload
