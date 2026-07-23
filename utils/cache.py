"""Optional Redis cache for session-adjacent data and rate-limit counters."""

from __future__ import annotations

import json
import os
from typing import Any

import time
from threading import Lock

_client = None
_redis_checked = False

_local_cache: dict[str, tuple[str, float]] = {}  # key -> (json_str, expire_at)
_local_cache_lock = Lock()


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
    if r:
        try:
            raw = r.get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception:
            return None
    # In-memory fallback
    now = time.time()
    with _local_cache_lock:
        val = _local_cache.get(key)
        if not val:
            return None
        json_str, expire_at = val
        if expire_at < now:
            _local_cache.pop(key, None)
            return None
        return json.loads(json_str)


def cache_set(key: str, value: Any, ttl_seconds: int = 300) -> None:
    r = _get_client()
    if r:
        try:
            r.setex(key, ttl_seconds, json.dumps(value))
        except Exception:
            pass
        return
    # In-memory fallback
    now = time.time()
    expire_at = now + ttl_seconds
    with _local_cache_lock:
        _local_cache[key] = (json.dumps(value), expire_at)


def cache_delete(key: str) -> None:
    r = _get_client()
    if r:
        try:
            r.delete(key)
        except Exception:
            pass
        return
    # In-memory fallback
    with _local_cache_lock:
        _local_cache.pop(key, None)

