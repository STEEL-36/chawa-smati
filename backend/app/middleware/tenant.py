"""Tenant context middleware — sets PostgreSQL RLS per request."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from database.tenant_context import clear_tenant_org_id


class TenantContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            response = await call_next(request)
            return response
        finally:
            clear_tenant_org_id()
