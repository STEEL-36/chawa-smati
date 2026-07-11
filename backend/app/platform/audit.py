"""Platform audit logging."""

from __future__ import annotations

from database.db import PlatformAuditLogRow, get_session


def platform_audit_log(
    action: str,
    *,
    platform_user_id: int | None = None,
    resource_type: str = "",
    resource_id: str = "",
    details: str = "",
    ip_address: str = "",
) -> None:
    with get_session() as db:
        db.add(
            PlatformAuditLogRow(
                platform_user_id=platform_user_id,
                action=action,
                resource_type=resource_type,
                resource_id=str(resource_id) if resource_id else "",
                details=details or "",
                ip_address=ip_address or "",
            )
        )
        db.commit()
