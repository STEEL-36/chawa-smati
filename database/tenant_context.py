"""Per-request tenant context for PostgreSQL Row Level Security."""

from __future__ import annotations

from contextvars import ContextVar

_tenant_org_id: ContextVar[int | None] = ContextVar("tenant_org_id", default=None)


def set_tenant_org_id(org_id: int | None) -> None:
    _tenant_org_id.set(org_id)


def get_tenant_org_id() -> int | None:
    return _tenant_org_id.get()


def clear_tenant_org_id() -> None:
    _tenant_org_id.set(None)
