"""Per-tenant storage quotas and usage tracking."""

from __future__ import annotations

import json
import os

from database.db import OrganizationRow, get_session

_MB = 1024 * 1024
_DEFAULT_QUOTA = int(os.getenv("DEFAULT_STORAGE_QUOTA_MB", "5120")) * _MB  # 5 GB


def _fmt_gb(n: int) -> str:
    if n >= 1024 * 1024 * 1024:
        return f"{n / (1024 ** 3):.1f} GB"
    return f"{n // _MB} MB"


def get_quota_bytes(organization_id: int | None) -> int:
    if not organization_id:
        return _DEFAULT_QUOTA
    with get_session() as db:
        row = db.get(OrganizationRow, organization_id)
        if not row:
            return _DEFAULT_QUOTA
        try:
            settings = json.loads(row.settings_json or "{}")
        except json.JSONDecodeError:
            settings = {}
        raw = settings.get("storage_quota_bytes")
        if raw is not None:
            try:
                return max(0, int(raw))
            except (TypeError, ValueError):
                pass
        raw_mb = settings.get("storage_quota_mb")
        if raw_mb is not None:
            try:
                return max(0, int(raw_mb)) * _MB
            except (TypeError, ValueError):
                pass
    return _DEFAULT_QUOTA


def get_usage_bytes(organization_id: int | None) -> int:
    if not organization_id:
        return 0
    with get_session() as db:
        row = db.get(OrganizationRow, organization_id)
        if not row:
            return 0
        try:
            settings = json.loads(row.settings_json or "{}")
        except json.JSONDecodeError:
            settings = {}
        try:
            return max(0, int(settings.get("storage_bytes_used") or 0))
        except (TypeError, ValueError):
            return 0


def _save_usage(organization_id: int, usage: int) -> None:
    with get_session() as db:
        row = db.get(OrganizationRow, organization_id)
        if not row:
            return
        try:
            settings = json.loads(row.settings_json or "{}")
        except json.JSONDecodeError:
            settings = {}
        settings["storage_bytes_used"] = max(0, int(usage))
        row.settings_json = json.dumps(settings)
        db.commit()


def check_quota(organization_id: int | None, additional_bytes: int) -> None:
    if not organization_id or additional_bytes <= 0:
        return
    quota = get_quota_bytes(organization_id)
    used = get_usage_bytes(organization_id)
    if used + additional_bytes > quota:
        raise ValueError(
            f"Storage quota exceeded ({_fmt_gb(used)} of {_fmt_gb(quota)} used). "
            "Delete old files or contact support to increase your plan."
        )


def add_usage(organization_id: int | None, nbytes: int) -> None:
    if not organization_id or nbytes <= 0:
        return
    used = get_usage_bytes(organization_id)
    _save_usage(organization_id, used + nbytes)


def remove_usage(organization_id: int | None, nbytes: int) -> None:
    if not organization_id or nbytes <= 0:
        return
    used = get_usage_bytes(organization_id)
    _save_usage(organization_id, max(0, used - nbytes))


def quota_summary(organization_id: int | None) -> dict:
    quota = get_quota_bytes(organization_id)
    used = get_usage_bytes(organization_id)
    return {
        "quota_bytes": quota,
        "used_bytes": used,
        "remaining_bytes": max(0, quota - used),
        "quota_label": _fmt_gb(quota),
        "used_label": _fmt_gb(used),
    }
