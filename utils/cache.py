"""Optional Redis cache for session-adjacent data and rate-limit counters."""

from __future__ import annotations

import json
import os
from typing import Any

_client = None
_redis_checked = False


def redis_enabled() -> bool:
    return bool((os.getenv("REDIS_URL") or "").strip())


def _get_client():
    global _client, _redis_checked
    if _redis_checked:
        return _client
    _redis_checked = True
    url = (os.getenv("REDIS_URL") or "").strip()
    if not url:
        return None
    try:
        import redis

        _client = redis.from_url(url, decode_responses=True)
        _client.ping()
    except Exception:
        _client = None
    return _client


def cache_get(key: str) -> Any | None:
    r = _get_client()
    if not r:
        return None
    try:
        raw = r.get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception:
        return None


def cache_set(key: str, value: Any, ttl_seconds: int = 300) -> None:
    r = _get_client()
    if not r:
        return
    try:
        r.setex(key, ttl_seconds, json.dumps(value))
    except Exception:
        pass


def cache_delete(key: str) -> None:
    r = _get_client()
    if not r:
        return
    try:
        r.delete(key)
    except Exception:
        pass
