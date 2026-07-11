"""Platform operator JWT tokens."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt

from backend.app.core.config import get_settings


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_platform_access_token(
    *,
    sub: str,
    platform_user_id: int,
    platform_role: str,
    jti: str | None = None,
) -> str:
    settings = get_settings()
    expire = _now() + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": sub,
        "platform_user_id": platform_user_id,
        "platform_role": platform_role,
        "type": "platform",
        "token_kind": "access",
        "jti": jti or uuid.uuid4().hex,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_platform_refresh_token(
    *,
    sub: str,
    platform_user_id: int,
    platform_role: str,
    jti: str | None = None,
) -> str:
    settings = get_settings()
    expire = _now() + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": sub,
        "platform_user_id": platform_user_id,
        "platform_role": platform_role,
        "type": "platform",
        "token_kind": "refresh",
        "jti": jti or uuid.uuid4().hex,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_platform_password_reset_token(*, platform_user_id: int, email: str) -> str:
    settings = get_settings()
    expire = _now() + timedelta(hours=1)
    payload = {
        "platform_user_id": platform_user_id,
        "sub": email,
        "type": "platform_password_reset",
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def verify_platform_token(token: str, *, expected_kind: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise ValueError("Invalid or expired token.") from exc
    if payload.get("type") != "platform":
        raise ValueError("Not a platform token.")
    if payload.get("token_kind") != expected_kind:
        raise ValueError("Invalid token type.")
    return payload


def verify_platform_password_reset_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise ValueError("Invalid or expired reset link.") from exc
    if payload.get("type") != "platform_password_reset":
        raise ValueError("Invalid reset token.")
    return payload
