"""Security audit logging."""

from __future__ import annotations

from database.db import AuditLogRow, get_session
from database.tenant_context import get_tenant_org_id
from utils.request_context import get_client_ip


def audit_log(
    action: str,
    *,
    organization_id: int | None = None,
    user_id: int | None = None,
    resource_type: str = "",
    resource_id: str = "",
    details: str = "",
    ip_address: str = "",
) -> None:
    oid = organization_id if organization_id is not None else get_tenant_org_id()
    ip = (ip_address or get_client_ip() or "")[:64]
    try:
        with get_session() as db:
            db.add(
                AuditLogRow(
                    organization_id=oid,
                    user_id=user_id,
                    action=(action or "unknown")[:80],
                    resource_type=(resource_type or "")[:80],
                    resource_id=str(resource_id or "")[:120],
                    details=(details or "")[:4000],
                    ip_address=ip,
                )
            )
            db.commit()
    except Exception:
        # Never break app flow if audit insert fails
        pass