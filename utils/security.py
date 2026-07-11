"""Security helpers — rate limiting, production checks, RBAC helpers."""

from __future__ import annotations

import os
import re
import time
from collections import defaultdict
from threading import Lock

from utils.cache import cache_get, cache_set, redis_enabled

_LOGIN_MAX_ATTEMPTS = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
_LOGIN_LOCKOUT_SECONDS = int(os.getenv("LOGIN_LOCKOUT_SECONDS", "900"))

_local_failures: dict[str, list[float]] = defaultdict(list)
_local_lock = Lock()

ALLOWED_UPLOAD_EXTENSIONS = frozenset({
    "pdf", "png", "jpg", "jpeg", "webp", "gif", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
})


def is_production() -> bool:
    env = (os.getenv("BIZTRACK_ENV") or os.getenv("APP_ENV") or "").strip().lower()
    return env in {"prod", "production"}


def public_registration_allowed() -> bool:
    if is_production():
        return os.getenv("BIZTRACK_ALLOW_PUBLIC_REGISTER", "false").strip().lower() in {
            "1", "true", "yes", "on",
        }
    return os.getenv("BIZTRACK_ALLOW_PUBLIC_REGISTER", "true").strip().lower() in {
        "1", "true", "yes", "on",
    }


def safe_user_message(exc: Exception, *, fallback: str = "Something went wrong.") -> str:
    """Avoid leaking stack/internal details in production UI."""
    if not is_production():
        return str(exc)
    msg = str(exc).strip()
    if not msg:
        return fallback
    # Allow known user-facing ValueError messages
    if isinstance(exc, ValueError):
        return msg
    return fallback


def _login_key(email: str) -> str:
    return f"login_fail:{(email or '').strip().lower()}"


def check_login_rate_limit(email: str) -> None:
    key = _login_key(email)
    if redis_enabled():
        data = cache_get(key) or {}
        locked_until = float(data.get("locked_until") or 0)
        if locked_until > time.time():
            mins = max(1, int((locked_until - time.time()) / 60))
            raise ValueError(f"Too many failed attempts. Try again in {mins} minute(s).")
        return

    now = time.time()
    with _local_lock:
        attempts = [t for t in _local_failures[key] if now - t < _LOGIN_LOCKOUT_SECONDS]
        _local_failures[key] = attempts
        if len(attempts) >= _LOGIN_MAX_ATTEMPTS:
            raise ValueError(
                f"Too many failed attempts. Try again in {_LOGIN_LOCKOUT_SECONDS // 60} minutes."
            )


def record_login_failure(email: str) -> None:
    key = _login_key(email)
    if redis_enabled():
        data = cache_get(key) or {"count": 0, "locked_until": 0}
        count = int(data.get("count") or 0) + 1
        locked_until = float(data.get("locked_until") or 0)
        if count >= _LOGIN_MAX_ATTEMPTS:
            locked_until = time.time() + _LOGIN_LOCKOUT_SECONDS
            count = 0
        cache_set(key, {"count": count, "locked_until": locked_until}, _LOGIN_LOCKOUT_SECONDS)
        return

    now = time.time()
    with _local_lock:
        attempts = [t for t in _local_failures[key] if now - t < _LOGIN_LOCKOUT_SECONDS]
        attempts.append(now)
        _local_failures[key] = attempts


def clear_login_attempts(email: str) -> None:
    key = _login_key(email)
    if redis_enabled():
        from utils.cache import cache_delete

        cache_delete(key)
        return
    with _local_lock:
        _local_failures.pop(key, None)


def require_module_access(auth, module: str) -> None:
    """Server-side module gate — mirrors UI can_access()."""
    user = getattr(auth, "_user", None) if auth else None
    if not user:
        raise ValueError("You must be logged in.")
    if not user.can_access(module):
        raise ValueError("You do not have permission for this action.")


def require_any_module_access(auth, *modules: str) -> None:
    """Allow if the user can access any of the listed modules (Flet cross-module wiring)."""
    user = getattr(auth, "_user", None) if auth else None
    if not user:
        raise ValueError("You must be logged in.")
    if not modules:
        raise ValueError("You do not have permission for this action.")
    if not any(user.can_access(m) for m in modules):
        raise ValueError("You do not have permission for this action.")


def require_workspace_roles(auth, *roles: str) -> None:
    user = getattr(auth, "_user", None) if auth else None
    if not user:
        raise ValueError("You must be logged in.")
    if user.role not in roles:
        raise ValueError("You do not have permission for this action.")


def require_org_member(auth, organization_id: int) -> None:
    if not getattr(auth, "_user", None):
        raise ValueError("You must be logged in.")
    if auth.organization_id != organization_id:
        raise ValueError("Access denied for this workspace.")


def validate_upload_extension(filename: str, *, label: str = "File") -> str:
    raw = (filename or "").strip()
    base = os.path.basename(raw)
    if not base or base in {".", ".."}:
        raise ValueError(f"{label} name is invalid.")
    ext = os.path.splitext(base)[1].lower().lstrip(".")
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(
            f"{label} type not allowed. Use: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}."
        )
    if re.search(r"[^\w.\-]", base):
        raise ValueError(f"{label} name contains invalid characters.")
    return base
