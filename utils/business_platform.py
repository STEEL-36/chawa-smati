"""
Configuration-Driven Business Platform — additive capabilities.

Missing / empty config → production-identical behaviour (retail no-op).
Does not replace Adaptive Workspace, Industry Templates, or Industry Workflows.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime
from typing import Any

# ── Namespaces in organizations.settings_json (additive) ─────────────────────
PLATFORM_NAMESPACES = (
    "workflow_definition",  # Phase 1 — tenant process override
    "automation_rules",     # Phase 2
    "custom_field_defs",    # Phase 3
    "document_templates",   # Phase 4
    "approval_flows",       # Phase 5
    "dashboard_layout",     # Phase 8
    "business_rules",       # Phase 9
)

# Empty defaults — resolve identically to pre-platform behaviour
EMPTY_WORKFLOW_DEFINITION: dict[str, Any] = {
    "enabled": False,
    "source": "none",  # none | industry | custom
    "override": None,  # full or partial process dict when custom
}

EMPTY_AUTOMATION_RULES: dict[str, Any] = {"rules": []}
EMPTY_CUSTOM_FIELD_DEFS: dict[str, Any] = {"fields": []}
EMPTY_DOCUMENT_TEMPLATES: dict[str, Any] = {"templates": []}
EMPTY_APPROVAL_FLOWS: dict[str, Any] = {"flows": []}
EMPTY_DASHBOARD_LAYOUT: dict[str, Any] = {"enabled": False, "widgets": [], "saved": []}
EMPTY_BUSINESS_RULES: dict[str, Any] = {"rules": []}

NAMESPACE_DEFAULTS: dict[str, dict[str, Any]] = {
    "workflow_definition": EMPTY_WORKFLOW_DEFINITION,
    "automation_rules": EMPTY_AUTOMATION_RULES,
    "custom_field_defs": EMPTY_CUSTOM_FIELD_DEFS,
    "document_templates": EMPTY_DOCUMENT_TEMPLATES,
    "approval_flows": EMPTY_APPROVAL_FLOWS,
    "dashboard_layout": EMPTY_DASHBOARD_LAYOUT,
    "business_rules": EMPTY_BUSINESS_RULES,
}

# Automation WHEN triggers (config keys — no industry hardcoding)
AUTOMATION_TRIGGERS = (
    "job_completed",
    "job_stage_entered",
    "appointment_finished",
    "invoice_paid",
    "customer_created",
    "service_started",
    "stock_below_minimum",
    "subscription_renewed",
)

AUTOMATION_ACTIONS = (
    "generate_invoice",
    "consume_materials",
    "send_notification",
    "create_task",
    "assign_technician",
    "schedule_follow_up",
    "send_email",
    "send_sms",
    "webhook",
    "queue_background_job",
)

CUSTOM_FIELD_ENTITY_TYPES = (
    "customer",
    "product",
    "job_card",
    "invoice",
    "opportunity",
    "resource",
    "scheduled_event",
)

RESOURCE_TYPES = (
    "employee",
    "technician",
    "doctor",
    "vehicle",
    "printer",
    "machine",
    "room",
    "chair",
    "equipment",
    "other",
)

DOCUMENT_TEMPLATE_KINDS = (
    "quotation",
    "work_order",
    "repair_order",
    "treatment_sheet",
    "delivery_note",
    "job_completion_report",
    "installation_report",
    "production_order",
    "service_report",
    "invoice",
    "receipt",
)


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any] | None) -> dict[str, Any]:
    """Recursive dict merge; overlay wins. Lists in overlay replace entirely."""
    out = copy.deepcopy(base)
    if not isinstance(overlay, dict):
        return out
    for k, v in overlay.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def normalize_workflow_definition(raw: dict | None) -> dict[str, Any]:
    from utils.platform_hardening import MAX_STAGES, assert_payload_size

    out = copy.deepcopy(EMPTY_WORKFLOW_DEFINITION)
    if not isinstance(raw, dict):
        return out
    assert_payload_size(raw, label="workflow_definition")
    out["enabled"] = bool(raw.get("enabled"))
    src = str(raw.get("source") or "none").strip().lower()
    if src not in ("none", "industry", "custom"):
        src = "none"
    out["source"] = src
    ov = raw.get("override")
    if isinstance(ov, dict):
        stages = ov.get("stages")
        if isinstance(stages, list) and len(stages) > MAX_STAGES:
            ov = {**ov, "stages": stages[:MAX_STAGES]}
        out["override"] = ov
    else:
        out["override"] = None
    # Stage designer extras preserved inside override / top-level meta
    for key in ("colours", "icons", "meta"):
        if key in raw:
            out[key] = raw[key]
    return out


def normalize_automation_rules(raw: dict | None) -> dict[str, Any]:
    from utils.platform_hardening import MAX_ACTIONS_PER_RULE, MAX_CONDITIONS, MAX_RULES

    out = copy.deepcopy(EMPTY_AUTOMATION_RULES)
    if not isinstance(raw, dict):
        return out
    rules = raw.get("rules")
    if not isinstance(rules, list):
        return out
    cleaned = []
    for r in rules[:MAX_RULES]:
        if not isinstance(r, dict):
            continue
        trigger = str(r.get("when") or r.get("trigger") or "").strip().lower()
        if trigger not in AUTOMATION_TRIGGERS:
            continue
        actions = r.get("then") or r.get("actions") or []
        if not isinstance(actions, list):
            actions = [actions] if isinstance(actions, dict) else []
        conditions = r.get("conditions") if isinstance(r.get("conditions"), list) else []
        cleaned.append(
            {
                "id": str(r.get("id") or f"rule_{len(cleaned)+1}")[:80],
                "name": str(r.get("name") or trigger)[:120],
                "enabled": bool(r.get("enabled", True)),
                "when": trigger,
                "conditions": conditions[:MAX_CONDITIONS],
                "then": [
                    {
                        "action": str(a.get("action") or "").strip().lower(),
                        "params": a.get("params") if isinstance(a.get("params"), dict) else {},
                    }
                    for a in actions[:MAX_ACTIONS_PER_RULE]
                    if isinstance(a, dict) and str(a.get("action") or "").strip().lower() in AUTOMATION_ACTIONS
                ],
            }
        )
    out["rules"] = cleaned
    return out


def normalize_custom_field_defs(raw: dict | None) -> dict[str, Any]:
    from utils.platform_hardening import MAX_FIELDS

    out = copy.deepcopy(EMPTY_CUSTOM_FIELD_DEFS)
    if not isinstance(raw, dict):
        return out
    fields = raw.get("fields")
    if not isinstance(fields, list):
        return out
    cleaned = []
    for f in fields[:MAX_FIELDS]:
        if not isinstance(f, dict):
            continue
        key = str(f.get("key") or "").strip().lower().replace(" ", "_")[:64]
        entity = str(f.get("entity_type") or "").strip().lower()
        if not key or entity not in CUSTOM_FIELD_ENTITY_TYPES:
            continue
        options = f.get("options") if isinstance(f.get("options"), list) else []
        cleaned.append(
            {
                "key": key,
                "label": str(f.get("label") or key)[:120],
                "entity_type": entity,
                "field_type": str(f.get("field_type") or "text")[:32],
                "required": bool(f.get("required")),
                "options": [str(o)[:120] for o in options[:50]],
                "industry_hint": str(f.get("industry_hint") or "")[:64] or None,
            }
        )
    out["fields"] = cleaned
    return out


def normalize_document_templates(raw: dict | None) -> dict[str, Any]:
    from utils.platform_hardening import MAX_TEMPLATES

    out = copy.deepcopy(EMPTY_DOCUMENT_TEMPLATES)
    if not isinstance(raw, dict):
        return out
    templates = raw.get("templates")
    if not isinstance(templates, list):
        return out
    cleaned = []
    for t in templates[:MAX_TEMPLATES]:
        if not isinstance(t, dict):
            continue
        kind = str(t.get("kind") or "").strip().lower()
        if kind not in DOCUMENT_TEMPLATE_KINDS:
            continue
        cleaned.append(
            {
                "id": str(t.get("id") or kind)[:80],
                "kind": kind,
                "name": str(t.get("name") or kind.replace("_", " ").title())[:120],
                "enabled": bool(t.get("enabled", True)),
                "body_html": str(t.get("body_html") or "")[:20000],
                "header": str(t.get("header") or "")[:2000],
                "footer": str(t.get("footer") or "")[:2000],
                "use_invoice_pdf_engine": bool(t.get("use_invoice_pdf_engine", True)),
            }
        )
    out["templates"] = cleaned
    return out


def normalize_approval_flows(raw: dict | None) -> dict[str, Any]:
    from utils.platform_hardening import MAX_FLOWS, MAX_STAGES

    out = copy.deepcopy(EMPTY_APPROVAL_FLOWS)
    if not isinstance(raw, dict):
        return out
    flows = raw.get("flows")
    if not isinstance(flows, list):
        return out
    cleaned = []
    for f in flows[:MAX_FLOWS]:
        if not isinstance(f, dict):
            continue
        steps = f.get("steps") if isinstance(f.get("steps"), list) else []
        cleaned.append(
            {
                "id": str(f.get("id") or f"flow_{len(cleaned)+1}")[:80],
                "name": str(f.get("name") or "Approval")[:120],
                "trigger": str(f.get("trigger") or "manual")[:64],
                "mode": str(f.get("mode") or "sequential").lower()[:20],  # sequential|parallel|auto
                "steps": steps[:MAX_STAGES],
                "escalation_hours": f.get("escalation_hours"),
                "expiry_hours": f.get("expiry_hours"),
                "enabled": bool(f.get("enabled", True)),
            }
        )
    out["flows"] = cleaned
    return out


def normalize_dashboard_layout(raw: dict | None) -> dict[str, Any]:
    from utils.platform_hardening import MAX_WIDGETS

    out = copy.deepcopy(EMPTY_DASHBOARD_LAYOUT)
    if not isinstance(raw, dict):
        return out
    out["enabled"] = bool(raw.get("enabled"))
    widgets = raw.get("widgets")
    if isinstance(widgets, list):
        out["widgets"] = widgets[:MAX_WIDGETS]
    else:
        out["widgets"] = []
    saved = raw.get("saved")
    out["saved"] = saved[:MAX_WIDGETS] if isinstance(saved, list) else []
    return out


def normalize_business_rules(raw: dict | None) -> dict[str, Any]:
    from utils.platform_hardening import MAX_ACTIONS_PER_RULE, MAX_CONDITIONS, MAX_RULES

    out = copy.deepcopy(EMPTY_BUSINESS_RULES)
    if not isinstance(raw, dict):
        return out
    rules = raw.get("rules")
    if not isinstance(rules, list):
        return out
    cleaned = []
    for r in rules[:MAX_RULES]:
        if not isinstance(r, dict):
            continue
        when = r.get("when") if isinstance(r.get("when"), list) else []
        then = r.get("then") if isinstance(r.get("then"), list) else []
        cleaned.append(
            {
                "id": str(r.get("id") or f"br_{len(cleaned)+1}")[:80],
                "name": str(r.get("name") or "Rule")[:120],
                "enabled": bool(r.get("enabled", True)),
                "when": when[:MAX_CONDITIONS],
                "then": then[:MAX_ACTIONS_PER_RULE],
            }
        )
    out["rules"] = cleaned
    return out


NORMALIZERS = {
    "workflow_definition": normalize_workflow_definition,
    "automation_rules": normalize_automation_rules,
    "custom_field_defs": normalize_custom_field_defs,
    "document_templates": normalize_document_templates,
    "approval_flows": normalize_approval_flows,
    "dashboard_layout": normalize_dashboard_layout,
    "business_rules": normalize_business_rules,
}


def apply_workflow_override(industry_process: dict[str, Any], definition: dict | None) -> dict[str, Any]:
    """
    Merge tenant workflow designer override onto industry/default process.
    definition.enabled False or source none → return industry_process unchanged.
    """
    defn = normalize_workflow_definition(definition)
    if not defn.get("enabled") or defn.get("source") in ("none", None):
        return industry_process
    if defn.get("source") == "industry" and not defn.get("override"):
        return industry_process
    overlay = defn.get("override")
    if not isinstance(overlay, dict) or not overlay:
        return industry_process
    # Custom designer: merge onto industry base (or empty enabled process)
    base = copy.deepcopy(industry_process)
    if not base.get("enabled") and overlay.get("stages"):
        base["enabled"] = True
        base["entity"] = overlay.get("entity") or base.get("entity") or "job_card"
        base["key"] = overlay.get("key") or base.get("key") or "custom"
        base["label"] = overlay.get("label") or base.get("label") or "Custom Workflow"
    merged = _deep_merge(base, overlay)
    # Designer extras on stages
    for stage in merged.get("stages") or []:
        if not isinstance(stage, dict):
            continue
        stage.setdefault("colour", stage.get("color") or "#64748b")
        stage.setdefault("icon", stage.get("icon") or "circle")
        stage.setdefault("estimated_duration_minutes", stage.get("estimated_duration_minutes"))
        stage.setdefault("required_permission", stage.get("required_permission"))
        stage.setdefault("parallel_group", stage.get("parallel_group"))
    merged["completion_rules"] = overlay.get("completion_rules") or merged.get("completion_rules") or {}
    merged["reopen_rules"] = overlay.get("reopen_rules") or merged.get("reopen_rules") or {}
    merged["designer"] = True
    return merged


def apply_dashboard_layout(pack_dashboard: dict[str, Any], layout: dict | None) -> dict[str, Any]:
    lay = normalize_dashboard_layout(layout)
    if not lay.get("enabled") or not lay.get("widgets"):
        return pack_dashboard
    out = copy.deepcopy(pack_dashboard)
    # Prefer tenant widget order as priority keys when they match known ids
    priority = []
    for w in lay["widgets"]:
        if isinstance(w, str):
            priority.append(w)
        elif isinstance(w, dict) and w.get("id"):
            priority.append(str(w["id"]))
    if priority:
        out["priority"] = priority
    out["custom_layout"] = True
    return out


def eval_conditions(conditions: list, context: dict[str, Any]) -> bool:
    """Simple AND conditions: {field, op, value}. Empty → True."""
    if not conditions:
        return True
    for c in conditions:
        if not isinstance(c, dict):
            return False
        field = str(c.get("field") or "")
        op = str(c.get("op") or "eq").lower()
        expected = c.get("value")
        actual = context.get(field)
        if op == "eq" and actual != expected:
            return False
        if op == "neq" and actual == expected:
            return False
        if op == "gt":
            try:
                if float(actual) <= float(expected):
                    return False
            except (TypeError, ValueError):
                return False
        if op == "lt":
            try:
                if float(actual) >= float(expected):
                    return False
            except (TypeError, ValueError):
                return False
        if op == "in":
            if actual not in (expected if isinstance(expected, list) else [expected]):
                return False
        if op == "exists" and actual in (None, "", [], {}):
            return False
    return True


def matching_automations(rules_cfg: dict | None, trigger: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = normalize_automation_rules(rules_cfg)
    out = []
    for rule in cfg["rules"]:
        if not rule.get("enabled"):
            continue
        if rule.get("when") != trigger:
            continue
        if not eval_conditions(rule.get("conditions") or [], context):
            continue
        out.append(rule)
    return out


def matching_business_rules(rules_cfg: dict | None, context: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = normalize_business_rules(rules_cfg)
    out = []
    for rule in cfg["rules"]:
        if not rule.get("enabled"):
            continue
        if eval_conditions(rule.get("when") or [], context):
            out.append(rule)
    return out


def export_process_bundle(
    *,
    workspace: dict,
    services: dict,
    process: dict,
    platform: dict[str, Any],
) -> dict[str, Any]:
    """Phase 10 — exportable industry/process marketplace bundle."""
    return {
        "format": "tiba_process_bundle_v1",
        "exported_at": datetime.now().isoformat() + "Z",
        "workspace": {
            "mode": workspace.get("mode"),
            "industry": workspace.get("industry"),
            "inventory_mode": workspace.get("inventory_mode"),
        },
        "services": services,
        "process": process,
        "platform": platform,
    }


def parse_import_bundle(raw: dict | None) -> dict[str, Any]:
    from utils.platform_hardening import MAX_BUNDLE_BYTES, assert_payload_size

    if not isinstance(raw, dict):
        raise ValueError("Invalid bundle.")
    assert_payload_size(raw, limit=MAX_BUNDLE_BYTES, label="import bundle")
    if raw.get("format") not in ("tiba_process_bundle_v1", None):
        # Allow missing format for flexibility but require workspace or process
        if "workspace" not in raw and "process" not in raw:
            raise ValueError("Unsupported bundle format.")
    return {
        "workspace": raw.get("workspace") if isinstance(raw.get("workspace"), dict) else {},
        "services": raw.get("services") if isinstance(raw.get("services"), dict) else {},
        "process": raw.get("process") if isinstance(raw.get("process"), dict) else {},
        "platform": raw.get("platform") if isinstance(raw.get("platform"), dict) else {},
    }
