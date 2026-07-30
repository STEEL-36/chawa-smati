"""
Production hardening helpers for the Business Platform API.

Additive only — empty config remains a retail no-op.
"""

from __future__ import annotations

import json
from typing import Any

# Hard limits — keep configs bounded for multi-tenant safety.
MAX_JSON_BYTES = 256_000
MAX_RULES = 100
MAX_FIELDS = 100
MAX_TEMPLATES = 40
MAX_FLOWS = 40
MAX_STAGES = 40
MAX_ACTIONS_PER_RULE = 10
MAX_CONDITIONS = 20
MAX_WIDGETS = 30
MAX_FIELD_VALUES = 50
MAX_VALUE_CHARS = 4000
MAX_CONTEXT_KEYS = 40
MAX_BUNDLE_BYTES = 512_000
MAX_TITLE = 200
MAX_NOTES = 2000
MAX_OUTBOX_LIMIT = 100


class PlatformPermissionError(PermissionError):
    """Raised when caller lacks role for a platform mutation."""


def estimate_json_bytes(data: Any) -> int:
    try:
        return len(json.dumps(data, default=str).encode("utf-8"))
    except Exception:
        return MAX_JSON_BYTES + 1


def assert_payload_size(data: Any, *, limit: int = MAX_JSON_BYTES, label: str = "payload") -> None:
    size = estimate_json_bytes(data)
    if size > limit:
        raise ValueError(f"{label} exceeds size limit ({size} > {limit} bytes).")


def clamp_str(value: Any, max_len: int) -> str:
    return str(value or "")[:max_len]


def user_role(auth) -> str:
    return str(getattr(getattr(auth, "current_user", None), "role", "") or "").lower()


def require_admin(auth) -> None:
    if user_role(auth) != "admin":
        raise PlatformPermissionError("Only workspace admins can change platform configuration.")


def require_admin_or_manager(auth) -> None:
    if user_role(auth) not in ("admin", "manager"):
        raise PlatformPermissionError("Admin or manager role required.")


def sanitize_context(context: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(context, dict):
        return {}
    out: dict[str, Any] = {}
    for i, (k, v) in enumerate(context.items()):
        if i >= MAX_CONTEXT_KEYS:
            break
        key = clamp_str(k, 64)
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[key] = clamp_str(v, MAX_VALUE_CHARS) if isinstance(v, str) else v
        elif isinstance(v, (list, dict)):
            # Keep nested payloads small
            assert_payload_size(v, limit=8_000, label=f"context.{key}")
            out[key] = v
        else:
            out[key] = clamp_str(v, MAX_VALUE_CHARS)
    return out
