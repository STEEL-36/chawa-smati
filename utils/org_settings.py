"""
Per-organization JSON settings in PostgreSQL (branding, CRM, restaurant ops).

Replaces scattered uploads/*.json files for multi-instance / backup consistency.
"""

from __future__ import annotations

import json
import os
from typing import Any

from database.db import OrganizationRow, get_session


def _legacy_path(kind: str, org_id: int) -> str:
    names = {
        "branding": f"branding_org_{org_id}.json",
        "crm": f"crm_org_{org_id}.json",
        "restaurant": f"restaurant_ops_org_{org_id}.json",
    }
    return os.path.join("uploads", names[kind])


def _read_legacy_file(path: str, nested_key: str | None = None) -> dict:
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f) or {}
        if nested_key and isinstance(data, dict):
            inner = data.get(nested_key)
            return inner if isinstance(inner, dict) else data
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _load_org_settings(db, org_id: int) -> dict:
    row = db.get(OrganizationRow, org_id)
    if not row:
        return {}
    raw = getattr(row, "settings_json", None) or ""
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_org_setting(org_id: int, namespace: str, *, migrate_legacy: bool = True) -> dict:
    """namespace: branding | crm | restaurant"""
    if not org_id:
        return {}
    with get_session() as db:
        settings = _load_org_settings(db, org_id)
        if namespace in settings and isinstance(settings[namespace], dict):
            return dict(settings[namespace])
        if not migrate_legacy:
            return {}
        legacy = _read_legacy_file(
            _legacy_path(namespace, org_id),
            nested_key="branding" if namespace == "branding" else None,
        )
        if legacy:
            settings[namespace] = legacy
            row = db.get(OrganizationRow, org_id)
            if row:
                row.settings_json = json.dumps(settings)
                db.commit()
        return legacy


def set_org_setting(org_id: int, namespace: str, data: dict) -> None:
    if not org_id:
        return
    with get_session() as db:
        row = db.get(OrganizationRow, org_id)
        if not row:
            return
        settings = _load_org_settings(db, org_id)
        settings[namespace] = data
        row.settings_json = json.dumps(settings)
        db.commit()
