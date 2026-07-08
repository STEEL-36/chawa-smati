"""In-process session idle timeout for Flet AuthService."""

from __future__ import annotations

import os
import time

_SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", "28800"))  # 8 hours default
_IDLE_CHECK_ATTR = "_session_last_activity"


def touch_session(auth) -> None:
    setattr(auth, _IDLE_CHECK_ATTR, time.time())


def check_session_idle(auth) -> None:
    user = getattr(auth, "_user", None)
    if not user:
        return
    last = float(getattr(auth, _IDLE_CHECK_ATTR, 0) or time.time())
    if time.time() - last > _SESSION_TTL:
        if hasattr(auth, "logout"):
            auth.logout()
        raise ValueError("Session expired. Please sign in again.")
    touch_session(auth)


def session_ttl_seconds() -> int:
    return _SESSION_TTL
