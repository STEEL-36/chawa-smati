"""Password reset tokens — signed JWT, no DB migration required."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from backend.app.core.config import get_settings
from database.db import UserRow, get_session


def create_password_reset_token(*, user_id: int, email: str) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(hours=1)
    
    # Secure token single-use: embed a slice of the user's current password hash.
    # When they use the token and update their password, the hash changes,
    # immediately invalidating the token.
    with get_session() as db:
        user = db.get(UserRow, user_id)
        current_hash = user.password_hash if user else ""
    
    payload = {
        "uid": user_id,
        "sub": email,
        "type": "password_reset",
        "h": current_hash[-12:] if current_hash else "",
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def verify_password_reset_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise ValueError("Invalid or expired reset link.") from exc
    if payload.get("type") != "password_reset":
        raise ValueError("Invalid reset token.")
        
    uid = payload.get("uid")
    if not uid:
        raise ValueError("Invalid token payload.")
        
    # Verify hash slice signature matches the user's current password hash
    with get_session() as db:
        user = db.get(UserRow, int(uid))
        if not user or not user.is_active:
            raise ValueError("User not found or inactive.")
        current_hash = user.password_hash or ""
        expected_slice = current_hash[-12:] if current_hash else ""
        if payload.get("h") != expected_slice:
            raise ValueError("This password reset link has already been used.")
            
    return payload


def apply_password_reset(user_id: int, new_password: str) -> None:
    from services.services import _pw_hash, _validate_password_rules
    from utils.audit import audit_log

    _validate_password_rules(new_password)
    with get_session() as db:
        row = db.get(UserRow, user_id)
        if not row or not row.is_active:
            raise ValueError("User not found.")
        row.password_hash = _pw_hash(new_password)
        db.commit()
    audit_log("user.password_reset", user_id=user_id, details="forgot-password-token")

