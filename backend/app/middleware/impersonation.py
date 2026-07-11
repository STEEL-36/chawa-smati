"""Block mutating tenant API calls during read-only impersonation."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from backend.app.auth.jwt import decode_token


class ImpersonationReadOnlyMiddleware(BaseHTTPMiddleware):
    MUTATING = {"POST", "PUT", "PATCH", "DELETE"}

    async def dispatch(self, request: Request, call_next):
        path = request.url.path or ""
        if path.startswith("/api/v1/platform"):
            return await call_next(request)
        if request.method not in self.MUTATING:
            return await call_next(request)
        auth_header = request.headers.get("authorization") or ""
        if not auth_header.lower().startswith("bearer "):
            return await call_next(request)
        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = decode_token(token)
        except Exception:
            return await call_next(request)
        if payload.get("impersonation_read_only"):
            return JSONResponse(
                status_code=403,
                content={"detail": "Read-only impersonation session cannot modify data."},
            )
        return await call_next(request)
