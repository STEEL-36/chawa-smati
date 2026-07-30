"""
Per-organization JSON settings in PostgreSQL (branding, CRM, restaurant ops, services, workspace).

Replaces scattered uploads/*.json files for multi-instance / backup consistency.
"""

from __future__ import annotations

import json
import os
from typing import Any

from database.db import OrganizationRow, get_session

# Additive service-management flags — all default False for existing tenants.
SERVICES_FLAG_DEFAULTS: dict[str, bool] = {
    "catalog": False,
    "job_cards": False,
    "appointments": False,
    "contracts": False,
    "field_service": False,
    "recurring": False,
    "warranty": False,
}

# Adaptive workspace — missing key resolves to retail (existing tenants unchanged).
WORKSPACE_DEFAULTS: dict[str, Any] = {
    "mode": "retail",
    "industry": None,
    "inventory_mode": "sales",
    "source": "legacy_default",
}

WORKSPACE_MODES = ("retail", "service", "hybrid")
INVENTORY_MODES = ("sales", "internal", "none")
WORKSPACE_SOURCES = ("legacy_default", "onboarding", "admin")

# Industry template keys (Phase 1: preset flags only).
INDUSTRY_TEMPLATES: dict[str, dict[str, Any]] = {
    # inventory_mode=none — knowledge / professional services
    "consultancy": {"inventory_mode": "none", "catalog": True, "job_cards": False},
    "law_firm": {"inventory_mode": "none", "catalog": True, "job_cards": False},
    "software_company": {"inventory_mode": "none", "catalog": True, "job_cards": False},
    "marketing_agency": {"inventory_mode": "none", "catalog": True, "job_cards": False},
    "accounting_firm": {"inventory_mode": "none", "catalog": True, "job_cards": False},
    # inventory_mode=internal + job cards — field / craft
    "garage": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    "salon": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    "spa": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    "cleaning_company": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    "printing_branding": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    "photography": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    "maintenance": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    "construction": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    "telecommunications_isp": {"inventory_mode": "internal", "catalog": True, "job_cards": True},
    # inventory_mode=internal, no job cards yet
    "hospital": {"inventory_mode": "internal", "catalog": True, "job_cards": False},
    "dental_clinic": {"inventory_mode": "internal", "catalog": True, "job_cards": False},
    "medical_laboratory": {"inventory_mode": "internal", "catalog": True, "job_cards": False},
    "hotel": {"inventory_mode": "internal", "catalog": True, "job_cards": False},
    "education": {"inventory_mode": "internal", "catalog": True, "job_cards": False},
    "other": {"inventory_mode": "internal", "catalog": True, "job_cards": False},
}

INDUSTRY_LABELS: dict[str, str] = {
    "garage": "Garage",
    "hospital": "Hospital",
    "dental_clinic": "Dental Clinic",
    "medical_laboratory": "Medical Laboratory",
    "salon": "Salon",
    "spa": "Spa",
    "software_company": "Software Company",
    "marketing_agency": "Marketing Agency",
    "accounting_firm": "Accounting Firm",
    "law_firm": "Law Firm",
    "construction": "Construction",
    "cleaning_company": "Cleaning Company",
    "telecommunications_isp": "Telecommunications / ISP",
    "printing_branding": "Printing & Branding",
    "photography": "Photography",
    "hotel": "Hotel",
    "education": "Education",
    "consultancy": "Consultancy",
    "maintenance": "Maintenance",
    "other": "Other",
}

# Industries that keep job_cards when workspace mode is hybrid.
_HYBRID_JOB_CARD_INDUSTRIES = frozenset({
    "garage", "salon", "spa", "cleaning_company", "printing_branding",
    "photography", "maintenance", "construction", "telecommunications_isp",
})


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


def resolve_workspace_config(raw: dict | None) -> dict[str, Any]:
    """Normalize workspace dict; missing/invalid → retail defaults (existing-tenant parity)."""
    out = dict(WORKSPACE_DEFAULTS)
    if not isinstance(raw, dict):
        return out
    mode = str(raw.get("mode") or "retail").strip().lower()
    if mode not in WORKSPACE_MODES:
        mode = "retail"
    inv = str(raw.get("inventory_mode") or "sales").strip().lower()
    if inv not in INVENTORY_MODES:
        inv = "sales"
    industry = raw.get("industry")
    if industry is not None:
        industry = str(industry).strip().lower() or None
        if industry and industry not in INDUSTRY_TEMPLATES:
            industry = "other" if mode in ("service", "hybrid") else None
    source = str(raw.get("source") or "legacy_default").strip().lower()
    if source not in WORKSPACE_SOURCES:
        source = "legacy_default"
    out["mode"] = mode
    out["inventory_mode"] = inv
    out["industry"] = industry
    out["source"] = source
    return out


def template_for_workspace(mode: str, industry: str | None = None) -> dict[str, Any]:
    """
    Resolve services flags + inventory_mode for a workspace selection.
    Does not persist — callers write via set_org_setting / apply_workspace_template.
    """
    mode = (mode or "retail").strip().lower()
    if mode not in WORKSPACE_MODES:
        mode = "retail"
    industry_key = (industry or "").strip().lower() or None

    if mode == "retail":
        return {
            "mode": "retail",
            "industry": None,
            "inventory_mode": "sales",
            "catalog": False,
            "job_cards": False,
        }

    tmpl = INDUSTRY_TEMPLATES.get(industry_key or "other", INDUSTRY_TEMPLATES["other"])
    catalog = bool(tmpl["catalog"])
    job_cards = bool(tmpl["job_cards"])
    inventory_mode = str(tmpl["inventory_mode"])

    if mode == "hybrid":
        # Hybrid sells products + services: keep sales inventory posture; catalog on.
        inventory_mode = "sales"
        catalog = True
        job_cards = bool(industry_key in _HYBRID_JOB_CARD_INDUSTRIES)

    return {
        "mode": mode,
        "industry": industry_key or "other",
        "inventory_mode": inventory_mode,
        "catalog": catalog,
        "job_cards": job_cards,
    }


def business_type_for_workspace(mode: str, *, restaurant: bool = False) -> str:
    """Compatible organizations.business_type string for profile / restaurant detection."""
    if restaurant:
        return "Restaurant / Food"
    mode = (mode or "retail").strip().lower()
    if mode == "retail":
        return "Retail"
    if mode == "service":
        return "Services"
    if mode == "hybrid":
        return "Services"
    return "Other"


def get_org_setting(org_id: int, namespace: str, *, migrate_legacy: bool = True) -> dict:
    """namespace: branding | crm | restaurant | services | workspace | platform ns…"""
    from utils.business_platform import NAMESPACE_DEFAULTS, NORMALIZERS, PLATFORM_NAMESPACES

    if not org_id:
        return {}
    with get_session() as db:
        settings = _load_org_settings(db, org_id)
        if namespace in settings and isinstance(settings[namespace], dict):
            data = dict(settings[namespace])
            if namespace == "services":
                return {
                    **SERVICES_FLAG_DEFAULTS,
                    **{k: bool(v) for k, v in data.items() if k in SERVICES_FLAG_DEFAULTS},
                }
            if namespace == "workspace":
                return resolve_workspace_config(data)
            if namespace in PLATFORM_NAMESPACES:
                norm = NORMALIZERS.get(namespace)
                return norm(data) if norm else data
            return data
        if namespace == "services":
            return dict(SERVICES_FLAG_DEFAULTS)
        if namespace == "workspace":
            return dict(WORKSPACE_DEFAULTS)
        if namespace in PLATFORM_NAMESPACES:
            return dict(NAMESPACE_DEFAULTS.get(namespace) or {})
        if not migrate_legacy:
            return {}
        if namespace not in ("branding", "crm", "restaurant"):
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
    from utils.business_platform import NORMALIZERS, PLATFORM_NAMESPACES

    if not org_id:
        return
    with get_session() as db:
        row = db.get(OrganizationRow, org_id)
        if not row:
            return
        settings = _load_org_settings(db, org_id)
        if namespace == "services":
            merged = dict(SERVICES_FLAG_DEFAULTS)
            existing = settings.get("services") if isinstance(settings.get("services"), dict) else {}
            merged.update({k: bool(v) for k, v in (existing or {}).items() if k in SERVICES_FLAG_DEFAULTS})
            merged.update({k: bool(v) for k, v in (data or {}).items() if k in SERVICES_FLAG_DEFAULTS})
            settings[namespace] = merged
        elif namespace == "workspace":
            existing = settings.get("workspace") if isinstance(settings.get("workspace"), dict) else {}
            merged_raw = {**(existing or {}), **(data or {})}
            settings[namespace] = resolve_workspace_config(merged_raw)
        elif namespace in PLATFORM_NAMESPACES:
            norm = NORMALIZERS.get(namespace)
            settings[namespace] = norm(data) if norm else (data if isinstance(data, dict) else {})
        else:
            settings[namespace] = data
        row.settings_json = json.dumps(settings)
        db.commit()


def get_services_flags(org_id: int) -> dict[str, bool]:
    """Resolved services feature flags (all False when unset)."""
    return get_org_setting(org_id, "services")


def is_services_flag_enabled(org_id: int, flag: str) -> bool:
    flags = get_services_flags(org_id)
    return bool(flags.get(flag, False))


def get_workspace_config(org_id: int) -> dict[str, Any]:
    """Resolved workspace config (retail defaults when unset)."""
    return get_org_setting(org_id, "workspace")


def get_workspace_pack(org_id: int | None = None, cfg: dict | None = None) -> dict[str, Any]:
    """
    Resolve intelligent industry pack for UI (terminology, nav, dashboard, reports).
    Missing / retail workspace → RETAIL_PACK (legacy-identical labels & empty nav overrides).
    Persisted inventory_mode wins over template default.
    Tenant workflow_definition / dashboard_layout overlays apply only when enabled.
    """
    from utils.business_platform import apply_dashboard_layout, apply_workflow_override
    from utils.industry_workflows import resolve_industry_process
    from utils.workspace_templates import merged_terminology, resolve_industry_pack

    base = cfg if isinstance(cfg, dict) else (
        get_workspace_config(org_id) if org_id else dict(WORKSPACE_DEFAULTS)
    )
    mode = str(base.get("mode") or "retail")
    pack = resolve_industry_pack(base.get("industry"), mode)
    inv = str(base.get("inventory_mode") or pack.get("inventory_mode") or "sales").strip().lower()
    if inv in INVENTORY_MODES:
        pack["inventory_mode"] = inv
    pack["terminology"] = merged_terminology(pack)
    # Additive industry process (disabled/empty for retail)
    process = resolve_industry_process(base.get("industry"), mode)
    # Phase 1: tenant workflow designer override (no-op when unset/disabled)
    if org_id:
        try:
            defn = get_org_setting(org_id, "workflow_definition")
            process = apply_workflow_override(process, defn)
        except Exception:
            pass
        try:
            layout = get_org_setting(org_id, "dashboard_layout")
            pack["dashboard"] = apply_dashboard_layout(pack.get("dashboard") or {}, layout)
        except Exception:
            pass
    pack["process"] = process
    wf = dict(pack.get("workflow") or {})
    wf["process_key"] = process.get("key")
    wf["process_enabled"] = bool(process.get("enabled"))
    wf["process_label"] = process.get("label")
    wf["designer"] = bool(process.get("designer"))
    pack["workflow"] = wf
    return pack


def workspace_api_payload(org_id: int) -> dict[str, Any]:
    """GET/PUT /settings/workspace response shape (additive pack fields)."""
    cfg = get_workspace_config(org_id)
    pack = get_workspace_pack(org_id, cfg=cfg)
    return {
        **cfg,
        "industry_labels": INDUSTRY_LABELS,
        "terminology": pack.get("terminology") or {},
        "nav": pack.get("nav") or {},
        "dashboard": pack.get("dashboard") or {},
        "reports": pack.get("reports") or {},
        "workflow": pack.get("workflow") or {},
        "process": pack.get("process") or {},
        "recommendations": pack.get("recommendations") or [],
        "document_types": pack.get("document_types") or [],
        "pack": pack,
    }


def apply_workspace_template(
    org_id: int,
    mode: str,
    industry: str | None = None,
    *,
    source: str = "onboarding",
    inventory_mode: str | None = None,
) -> dict[str, Any]:
    """
    Persist workspace config and apply Phase-1 services.* flag presets.
    Does not alter organizations.business_type (caller may set that separately).
    """
    if not org_id:
        return dict(WORKSPACE_DEFAULTS)
    resolved = template_for_workspace(mode, industry)
    if inventory_mode and str(inventory_mode).strip().lower() in INVENTORY_MODES:
        resolved["inventory_mode"] = str(inventory_mode).strip().lower()
    src = source if source in WORKSPACE_SOURCES else "onboarding"
    set_org_setting(
        org_id,
        "workspace",
        {
            "mode": resolved["mode"],
            "industry": resolved["industry"],
            "inventory_mode": resolved["inventory_mode"],
            "source": src,
        },
    )
    set_org_setting(
        org_id,
        "services",
        {
            "catalog": bool(resolved["catalog"]),
            "job_cards": bool(resolved["job_cards"]),
        },
    )
    return get_workspace_config(org_id)
