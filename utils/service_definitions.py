"""
Additive service definitions for catalog service products.

Stored as products.service_definition_json — does not change storable product behaviour.
Default / missing JSON → empty definition (identical to pre-feature products).
"""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

EMPTY_SERVICE_DEFINITION: dict[str, Any] = {
    "required_materials": [],
    "optional_materials": [],
    "estimated_labour_hours": None,
    "estimated_duration_minutes": None,
    "suggested_technician_ids": [],
    "tax_profile": None,
    # Additive industry workflow hooks (optional; ignored when unset)
    "workflow_key": None,
    "checklist": [],  # [{id, label, required}]
    "required_documents": [],
    "approval_required": False,
    "default_duration_minutes": None,  # alias preferred over estimated_duration when set
}


def _normalize_materials(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            pid = int(item.get("product_id"))
            qty = float(item.get("qty") if item.get("qty") is not None else item.get("quantity") or 1)
        except (TypeError, ValueError):
            continue
        if pid <= 0 or qty <= 0:
            continue
        out.append({"product_id": pid, "qty": qty})
    return out


def _normalize_checklist(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            sid = item.strip().lower().replace(" ", "_")[:64]
            out.append({"id": sid, "label": item.strip(), "required": False})
            continue
        if not isinstance(item, dict):
            continue
        iid = str(item.get("id") or item.get("label") or "").strip()
        if not iid:
            continue
        label = str(item.get("label") or iid).strip()
        out.append(
            {
                "id": iid[:64],
                "label": label[:200],
                "required": bool(item.get("required")),
            }
        )
    return out


def parse_service_definition(raw: str | dict | None) -> dict[str, Any]:
    out = deepcopy(EMPTY_SERVICE_DEFINITION)
    data: dict | None = None
    if isinstance(raw, dict):
        data = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            data = parsed if isinstance(parsed, dict) else None
        except Exception:
            data = None
    if not data:
        return out
    out["required_materials"] = _normalize_materials(data.get("required_materials"))
    out["optional_materials"] = _normalize_materials(data.get("optional_materials"))
    for key in ("estimated_labour_hours", "estimated_duration_minutes", "default_duration_minutes"):
        val = data.get(key)
        if val is None or val == "":
            out[key] = None
        else:
            try:
                out[key] = float(val)
            except (TypeError, ValueError):
                out[key] = None
    # Prefer explicit default_duration when estimated is empty
    if out.get("default_duration_minutes") and not out.get("estimated_duration_minutes"):
        out["estimated_duration_minutes"] = out["default_duration_minutes"]
    tech = data.get("suggested_technician_ids")
    if isinstance(tech, list):
        ids: list[int] = []
        for t in tech:
            try:
                ids.append(int(t))
            except (TypeError, ValueError):
                continue
        out["suggested_technician_ids"] = ids
    tp = data.get("tax_profile")
    out["tax_profile"] = str(tp).strip() if tp not in (None, "") else None
    wk = data.get("workflow_key")
    out["workflow_key"] = str(wk).strip().lower() if wk not in (None, "") else None
    out["checklist"] = _normalize_checklist(data.get("checklist"))
    docs = data.get("required_documents")
    if isinstance(docs, list):
        out["required_documents"] = [str(d).strip() for d in docs if str(d).strip()][:20]
    out["approval_required"] = bool(data.get("approval_required"))
    return out


def dump_service_definition(data: dict | None) -> str:
    return json.dumps(parse_service_definition(data))
