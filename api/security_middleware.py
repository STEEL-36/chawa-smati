"""Security headers and basic API rate limiting."""

from __future__ import annotations

import os
import time
from collections import defaultdict
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from utils.request_context import set_client_ip
from utils.security import is_production

_local_hits: dict[str, list[float]] = defaultdict(list)
_local_lock = Lock()

_API_RATE_WINDOW = int(os.getenv("API_RATE_WINDOW_SECONDS", "60"))
_API_RATE_MAX = int(os.getenv("API_RATE_MAX_PER_IP", "120"))
_UPLOAD_RATE_MAX = int(os.getenv("UPLOAD_RATE_MAX_PER_IP", "30"))


def _client_ip(request: Request) -> str:
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if fwd:
        return fwd[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


def _check_rate(ip: str, *, limit: int) -> bool:
    from utils.cache import _get_client
    r = _get_client()
    now = time.time()
    key = f"rate_limit:{ip}:{limit}"
    
    if r:
        try:
            pipe = r.pipeline()
            pipe.incr(key)
            pipe.ttl(key)
            hits_count, ttl = pipe.execute()
            if hits_count == 1:
                r.expire(key, _API_RATE_WINDOW)
            elif ttl < 0:
                r.expire(key, _API_RATE_WINDOW)
            if hits_count > limit:
                return False
            return True
        except Exception:
            pass

    # In-memory fallback
    with _local_lock:
        hits = [t for t in _local_hits[key] if now - t < _API_RATE_WINDOW]
        if len(hits) >= limit:
            _local_hits[key] = hits
            return False
        hits.append(now)
        _local_hits[key] = hits
        
        # Memory leak mitigation: prune dictionary when size exceeds threshold
        if len(_local_hits) > 5000:
            _local_hits.clear()
                    
        return True


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path or ""
        ip = _client_ip(request)
        set_client_ip(ip)

        if path.startswith("/api/v1/uploads"):
            if not _check_rate(ip, limit=_UPLOAD_RATE_MAX):
                return Response("Too Many Requests", status_code=429)
        elif path.startswith("/api/"):
            if not _check_rate(ip, limit=_API_RATE_MAX):
                return Response("Too Many Requests", status_code=429)

        response: Response = await call_next(request)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        if is_production():
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        # CSP: only enforce in production by default.
        # (Flutter/Flet web can be picky across browsers; use CSP_ENABLED=true in dev to test.)
        csp_enabled = is_production() or (os.getenv("CSP_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"})
        if csp_enabled:
            # Flet/Flutter web (skwasm/CanvasKit) needs wasm, workers, and blob: URLs.
            csp = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' blob:; "
                "worker-src 'self' blob:; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob: https:; "
                "font-src 'self' data:; "
                "connect-src 'self' ws: wss: blob:; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self'"
            )
            response.headers.setdefault("Content-Security-Policy", csp)
        return response
