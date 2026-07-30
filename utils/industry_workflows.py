"""
Industry workflow processes — configuration-driven, additive to Adaptive Workspace.

Retail / missing industry → empty process (no stage gates, identical behaviour).
Does not create Vehicles/Patients/Projects modules; maps onto Job Cards + CRM.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

# Empty retail process — existing tenants: no stage validation, no automations.
RETAIL_PROCESS: dict[str, Any] = {
    "key": "retail",
    "label": "Retail Sales",
    "enabled": False,
    "entity": "sale",  # primary runtime entity (sale | job_card | crm)
    "stages": [],
    "transitions": {},  # stage -> [allowed next stages]
    "optional_stages": [],
    "initial_stage": None,
    "terminal_stages": [],
    "checklists": {},  # stage_id -> [{id, label, required}]
    "automations": [],  # [{on_enter, action, params}]
    "documents": ["invoice", "receipt"],
    "approvals": {},  # stage_id -> {roles: [], required: bool}
    "inventory": {"mode_hint": "sales", "consume_on_stages": []},
    "accounting": {"invoice_on_stages": [], "payment_on_stages": []},
    "notifications": [],  # [{on_enter, message_key}]
    "dashboard": {
        "widgets": ["margin", "avg_order", "stock", "sales_count"],
        "workflow_board": False,
    },
    "reports": {
        "focus": "inventory",
        "suggested": ["inventory", "sales", "financial"],
    },
    # Map process stage → coarse job_card status (when entity=job_card)
    "stage_status_map": {},
    # Soft CRM stage label overlays (keys stay new/qualified/…)
    "crm_stage_labels": {},
}


def _stage(sid: str, label: str, *, optional: bool = False, description: str = "") -> dict[str, Any]:
    return {
        "id": sid,
        "label": label,
        "optional": optional,
        "description": description,
    }


def _checklist(items: list[tuple[str, str, bool]]) -> list[dict[str, Any]]:
    return [{"id": i, "label": lab, "required": req} for i, lab, req in items]


def _process(
    *,
    key: str,
    label: str,
    entity: str,
    stages: list[dict[str, Any]],
    transitions: dict[str, list[str]],
    initial_stage: str,
    terminal_stages: list[str],
    checklists: dict[str, list[dict[str, Any]]] | None = None,
    automations: list[dict[str, Any]] | None = None,
    documents: list[str] | None = None,
    approvals: dict[str, Any] | None = None,
    inventory: dict[str, Any] | None = None,
    accounting: dict[str, Any] | None = None,
    notifications: list[dict[str, Any]] | None = None,
    dashboard: dict[str, Any] | None = None,
    reports: dict[str, Any] | None = None,
    stage_status_map: dict[str, str] | None = None,
    crm_stage_labels: dict[str, str] | None = None,
    optional_stages: list[str] | None = None,
) -> dict[str, Any]:
    out = deepcopy(RETAIL_PROCESS)
    out.update(
        {
            "key": key,
            "label": label,
            "enabled": True,
            "entity": entity,
            "stages": stages,
            "transitions": transitions,
            "optional_stages": optional_stages
            or [s["id"] for s in stages if s.get("optional")],
            "initial_stage": initial_stage,
            "terminal_stages": terminal_stages,
            "checklists": checklists or {},
            "automations": automations or [],
            "documents": documents or ["invoice"],
            "approvals": approvals or {},
            "inventory": inventory
            or {"mode_hint": "internal", "consume_on_stages": []},
            "accounting": accounting
            or {"invoice_on_stages": [], "payment_on_stages": []},
            "notifications": notifications or [],
            "dashboard": dashboard
            or {"widgets": ["sales_count", "margin"], "workflow_board": True},
            "reports": reports or {"focus": "revenue", "suggested": ["revenue"]},
            "stage_status_map": stage_status_map or {},
            "crm_stage_labels": crm_stage_labels or {},
        }
    )
    return out


INDUSTRY_PROCESSES: dict[str, dict[str, Any]] = {
    "garage": _process(
        key="garage",
        label="Garage Repair",
        entity="job_card",
        stages=[
            _stage("customer", "Customer"),
            _stage("vehicle", "Vehicle", description="Record vehicle details in notes/CRM"),
            _stage("inspection", "Inspection"),
            _stage("estimate", "Estimate"),
            _stage("approval", "Approval"),
            _stage("repair", "Repair Job"),
            _stage("parts_consumption", "Parts Consumption"),
            _stage("invoice", "Invoice"),
            _stage("payment", "Payment"),
            _stage("delivery", "Delivery"),
        ],
        transitions={
            "customer": ["vehicle", "inspection"],
            "vehicle": ["inspection"],
            "inspection": ["estimate", "approval"],
            "estimate": ["approval", "repair"],
            "approval": ["repair", "estimate"],
            "repair": ["parts_consumption", "invoice"],
            "parts_consumption": ["invoice", "repair"],
            "invoice": ["payment", "delivery"],
            "payment": ["delivery"],
            "delivery": [],
        },
        initial_stage="customer",
        terminal_stages=["delivery"],
        checklists={
            "repair": _checklist([
                ("oil_changed", "Oil changed", False),
                ("brake_tested", "Brake tested", True),
                ("road_test", "Road test", True),
            ]),
            "delivery": _checklist([
                ("customer_signed", "Customer signed off", True),
            ]),
        },
        automations=[
            {
                "on_enter": "parts_consumption",
                "action": "consume_line_materials",
                "params": {},
            },
            {
                "on_enter": "invoice",
                "action": "create_invoice_draft",
                "params": {"from_job_lines": True},
            },
            {
                "on_enter": "payment",
                "action": "notify",
                "params": {"message_key": "request_payment"},
            },
        ],
        documents=["estimate", "repair_order", "job_card", "invoice", "receipt"],
        approvals={"approval": {"roles": ["admin", "manager"], "required": True}},
        inventory={
            "mode_hint": "internal",
            "consume_on_stages": ["parts_consumption", "repair"],
        },
        accounting={
            "invoice_on_stages": ["invoice"],
            "payment_on_stages": ["payment"],
        },
        notifications=[
            {"on_enter": "approval", "message_key": "awaiting_customer_approval"},
            {"on_enter": "delivery", "message_key": "vehicle_ready"},
        ],
        dashboard={
            "widgets": ["sales_count", "margin", "stock", "open_jobs"],
            "workflow_board": True,
        },
        reports={
            "focus": "jobs",
            "suggested": ["repair_turnaround", "technician_productivity", "revenue"],
        },
        stage_status_map={
            "customer": "draft",
            "vehicle": "draft",
            "inspection": "scheduled",
            "estimate": "scheduled",
            "approval": "scheduled",
            "repair": "in_progress",
            "parts_consumption": "in_progress",
            "invoice": "completed",
            "payment": "completed",
            "delivery": "completed",
        },
    ),
    "salon": _process(
        key="salon",
        label="Salon Service",
        entity="job_card",
        stages=[
            _stage("appointment", "Appointment"),
            _stage("check_in", "Check-in"),
            _stage("service", "Service"),
            _stage("material_consumption", "Internal Material Consumption"),
            _stage("payment", "Payment"),
            _stage("next_appointment", "Next Appointment", optional=True),
        ],
        transitions={
            "appointment": ["check_in"],
            "check_in": ["service"],
            "service": ["material_consumption", "payment"],
            "material_consumption": ["payment"],
            "payment": ["next_appointment"],
            "next_appointment": [],
        },
        initial_stage="appointment",
        terminal_stages=["payment", "next_appointment"],
        checklists={
            "service": _checklist([
                ("hair_washed", "Hair washed", False),
                ("color_applied", "Color applied", False),
                ("treatment_finished", "Treatment finished", True),
            ]),
        },
        automations=[
            {
                "on_enter": "material_consumption",
                "action": "consume_line_materials",
                "params": {},
            },
            {
                "on_enter": "payment",
                "action": "create_invoice_draft",
                "params": {"from_job_lines": True},
            },
            {
                "on_enter": "payment",
                "action": "notify",
                "params": {"message_key": "request_payment"},
            },
        ],
        documents=["service_ticket", "invoice", "receipt"],
        inventory={
            "mode_hint": "internal",
            "consume_on_stages": ["material_consumption", "service"],
        },
        accounting={"invoice_on_stages": ["payment"], "payment_on_stages": ["payment"]},
        dashboard={
            "widgets": ["sales_count", "margin", "open_jobs"],
            "workflow_board": True,
        },
        reports={
            "focus": "appointments",
            "suggested": ["appointment_utilization", "revenue"],
        },
        stage_status_map={
            "appointment": "scheduled",
            "check_in": "in_progress",
            "service": "in_progress",
            "material_consumption": "in_progress",
            "payment": "completed",
            "next_appointment": "completed",
        },
    ),
    "printing_branding": _process(
        key="printing_branding",
        label="Print Production",
        entity="job_card",
        stages=[
            _stage("quotation", "Quotation"),
            _stage("artwork_approval", "Artwork Approval"),
            _stage("production", "Production"),
            _stage("material_consumption", "Material Consumption"),
            _stage("quality_check", "Quality Check"),
            _stage("delivery", "Delivery"),
            _stage("invoice", "Invoice"),
        ],
        transitions={
            "quotation": ["artwork_approval"],
            "artwork_approval": ["production", "quotation"],
            "production": ["material_consumption", "quality_check"],
            "material_consumption": ["quality_check", "production"],
            "quality_check": ["delivery", "production"],
            "delivery": ["invoice"],
            "invoice": [],
        },
        initial_stage="quotation",
        terminal_stages=["invoice"],
        checklists={
            "artwork_approval": _checklist([
                ("artwork_approved", "Artwork approved", True),
            ]),
            "production": _checklist([
                ("printed", "Printed", True),
                ("laminated", "Laminated", False),
                ("packed", "Packed", True),
            ]),
            "delivery": _checklist([
                ("delivered", "Delivered", True),
            ]),
        },
        automations=[
            {
                "on_enter": "material_consumption",
                "action": "consume_line_materials",
                "params": {},
            },
            {
                "on_enter": "invoice",
                "action": "create_invoice_draft",
                "params": {"from_job_lines": True},
            },
        ],
        documents=["quote", "production_order", "job_card", "invoice"],
        approvals={"artwork_approval": {"roles": ["admin", "manager"], "required": True}},
        inventory={
            "mode_hint": "internal",
            "consume_on_stages": ["material_consumption", "production"],
        },
        accounting={"invoice_on_stages": ["invoice"], "payment_on_stages": []},
        dashboard={
            "widgets": ["sales_count", "stock", "open_jobs", "production_status"],
            "workflow_board": True,
        },
        reports={
            "focus": "production",
            "suggested": ["production_throughput", "revenue", "inventory"],
        },
        stage_status_map={
            "quotation": "draft",
            "artwork_approval": "scheduled",
            "production": "in_progress",
            "material_consumption": "in_progress",
            "quality_check": "in_progress",
            "delivery": "completed",
            "invoice": "completed",
        },
    ),
    "hospital": _process(
        key="hospital",
        label="Clinic / Hospital",
        entity="job_card",
        stages=[
            _stage("registration", "Patient Registration"),
            _stage("appointment", "Appointment"),
            _stage("consultation", "Consultation"),
            _stage("treatment", "Treatment"),
            _stage("medicine_consumption", "Medicine Consumption"),
            _stage("invoice", "Invoice"),
            _stage("payment", "Payment"),
        ],
        transitions={
            "registration": ["appointment", "consultation"],
            "appointment": ["consultation"],
            "consultation": ["treatment"],
            "treatment": ["medicine_consumption", "invoice"],
            "medicine_consumption": ["invoice"],
            "invoice": ["payment"],
            "payment": [],
        },
        initial_stage="registration",
        terminal_stages=["payment"],
        checklists={
            "consultation": _checklist([
                ("vitals_taken", "Vitals taken", True),
            ]),
            "treatment": _checklist([
                ("prescription_issued", "Prescription issued", False),
            ]),
            "payment": _checklist([
                ("patient_discharged", "Patient discharged", True),
            ]),
        },
        automations=[
            {
                "on_enter": "medicine_consumption",
                "action": "consume_line_materials",
                "params": {},
            },
            {
                "on_enter": "invoice",
                "action": "create_invoice_draft",
                "params": {"from_job_lines": True},
            },
        ],
        documents=["treatment_record", "invoice", "receipt"],
        inventory={
            "mode_hint": "internal",
            "consume_on_stages": ["medicine_consumption", "treatment"],
        },
        accounting={
            "invoice_on_stages": ["invoice"],
            "payment_on_stages": ["payment"],
        },
        dashboard={
            "widgets": ["sales_count", "margin", "open_jobs"],
            "workflow_board": True,
        },
        reports={
            "focus": "revenue",
            "suggested": ["patient_volume", "treatment_revenue", "financial"],
        },
        stage_status_map={
            "registration": "draft",
            "appointment": "scheduled",
            "consultation": "in_progress",
            "treatment": "in_progress",
            "medicine_consumption": "in_progress",
            "invoice": "completed",
            "payment": "completed",
        },
        crm_stage_labels={"new": "Registration", "qualified": "Consultation"},
    ),
    "software_company": _process(
        key="software_company",
        label="Software Delivery",
        entity="crm",
        stages=[
            _stage("lead", "Lead"),
            _stage("project", "Project"),
            _stage("tasks", "Tasks"),
            _stage("time_tracking", "Time Tracking"),
            _stage("invoice", "Invoice"),
            _stage("payment", "Payment"),
        ],
        transitions={
            "lead": ["project"],
            "project": ["tasks"],
            "tasks": ["time_tracking", "invoice"],
            "time_tracking": ["invoice"],
            "invoice": ["payment"],
            "payment": [],
        },
        initial_stage="lead",
        terminal_stages=["payment"],
        automations=[
            {
                "on_enter": "invoice",
                "action": "notify",
                "params": {"message_key": "generate_invoice"},
            },
        ],
        documents=["proposal", "invoice"],
        inventory={"mode_hint": "none", "consume_on_stages": []},
        accounting={"invoice_on_stages": ["invoice"], "payment_on_stages": ["payment"]},
        dashboard={
            "widgets": ["sales_count", "margin", "pipeline"],
            "workflow_board": True,
        },
        reports={
            "focus": "projects",
            "suggested": ["project_profitability", "crm", "revenue"],
        },
        crm_stage_labels={
            "new": "Lead",
            "qualified": "Project",
            "proposal": "Tasks",
            "negotiation": "Time Tracking",
            "won": "Invoiced",
        },
    ),
    "consultancy": _process(
        key="consultancy",
        label="Consultancy Engagement",
        entity="crm",
        stages=[
            _stage("lead", "Lead"),
            _stage("meeting", "Meeting"),
            _stage("proposal", "Proposal"),
            _stage("project", "Project"),
            _stage("time_entry", "Time Entry"),
            _stage("invoice", "Invoice"),
        ],
        transitions={
            "lead": ["meeting"],
            "meeting": ["proposal"],
            "proposal": ["project", "meeting"],
            "project": ["time_entry", "invoice"],
            "time_entry": ["invoice"],
            "invoice": [],
        },
        initial_stage="lead",
        terminal_stages=["invoice"],
        automations=[
            {
                "on_enter": "invoice",
                "action": "notify",
                "params": {"message_key": "generate_invoice"},
            },
        ],
        documents=["proposal", "invoice"],
        inventory={"mode_hint": "none", "consume_on_stages": []},
        accounting={"invoice_on_stages": ["invoice"], "payment_on_stages": []},
        dashboard={
            "widgets": ["sales_count", "margin", "pipeline"],
            "workflow_board": True,
        },
        reports={
            "focus": "revenue",
            "suggested": ["project_profitability", "crm", "financial"],
        },
        crm_stage_labels={
            "new": "Lead",
            "qualified": "Meeting",
            "proposal": "Proposal",
            "negotiation": "Project",
            "won": "Invoiced",
        },
    ),
    "telecommunications_isp": _process(
        key="telecommunications_isp",
        label="ISP Field Service",
        entity="job_card",
        stages=[
            _stage("lead", "Lead"),
            _stage("site_survey", "Site Survey"),
            _stage("installation", "Installation"),
            _stage("equipment_assignment", "Equipment Assignment"),
            _stage("subscription", "Subscription"),
            _stage("recurring_billing", "Recurring Billing"),
            _stage("support_ticket", "Support Ticket", optional=True),
        ],
        transitions={
            "lead": ["site_survey"],
            "site_survey": ["installation"],
            "installation": ["equipment_assignment"],
            "equipment_assignment": ["subscription", "installation"],
            "subscription": ["recurring_billing", "support_ticket"],
            "recurring_billing": ["support_ticket"],
            "support_ticket": ["installation", "recurring_billing"],
        },
        initial_stage="lead",
        terminal_stages=["recurring_billing"],
        checklists={
            "installation": _checklist([
                ("router_installed", "Router installed", True),
                ("signal_tested", "Signal tested", True),
            ]),
            "equipment_assignment": _checklist([
                ("equipment_issued", "Equipment issued from inventory", True),
            ]),
        },
        automations=[
            {
                "on_enter": "equipment_assignment",
                "action": "consume_line_materials",
                "params": {},
            },
            {
                "on_enter": "subscription",
                "action": "notify",
                "params": {"message_key": "activate_subscription"},
            },
            {
                "on_enter": "recurring_billing",
                "action": "create_invoice_draft",
                "params": {"from_job_lines": True},
            },
        ],
        documents=["installation", "job_card", "invoice", "subscription"],
        inventory={
            "mode_hint": "internal",
            "consume_on_stages": ["equipment_assignment", "installation"],
        },
        accounting={
            "invoice_on_stages": ["recurring_billing"],
            "payment_on_stages": ["recurring_billing"],
        },
        dashboard={
            "widgets": ["sales_count", "stock", "open_jobs", "subscriptions"],
            "workflow_board": True,
        },
        reports={
            "focus": "subscriptions",
            "suggested": ["active_subscriptions", "installations", "revenue"],
        },
        stage_status_map={
            "lead": "draft",
            "site_survey": "scheduled",
            "installation": "in_progress",
            "equipment_assignment": "in_progress",
            "subscription": "completed",
            "recurring_billing": "completed",
            "support_ticket": "in_progress",
        },
        crm_stage_labels={"new": "Lead", "qualified": "Site Survey", "won": "Subscribed"},
    ),
}

# Aliases share process definitions
for _alias, _src in (
    ("spa", "salon"),
    ("dental_clinic", "hospital"),
    ("medical_laboratory", "hospital"),
    ("hotel", "hospital"),
    ("photography", "printing_branding"),
    ("maintenance", "garage"),
    ("construction", "garage"),
    ("cleaning_company", "garage"),
    ("law_firm", "consultancy"),
    ("marketing_agency", "consultancy"),
    ("accounting_firm", "consultancy"),
    ("education", "consultancy"),
):
    if _src in INDUSTRY_PROCESSES and _alias not in INDUSTRY_PROCESSES:
        INDUSTRY_PROCESSES[_alias] = deepcopy(INDUSTRY_PROCESSES[_src])
        INDUSTRY_PROCESSES[_alias]["key"] = _alias


def resolve_industry_process(industry: str | None, mode: str = "retail") -> dict[str, Any]:
    """Retail / missing industry → disabled RETAIL_PROCESS (zero behaviour change)."""
    mode = (mode or "retail").strip().lower()
    if mode == "retail" or not industry:
        return deepcopy(RETAIL_PROCESS)
    key = str(industry).strip().lower()
    proc = INDUSTRY_PROCESSES.get(key)
    if not proc:
        # Generic service/hybrid without known industry — light CRM guidance only
        if mode in ("service", "hybrid"):
            return deepcopy(INDUSTRY_PROCESSES.get("consultancy") or RETAIL_PROCESS)
        return deepcopy(RETAIL_PROCESS)
    out = deepcopy(proc)
    if mode == "hybrid":
        # Hybrid keeps process but allows mixed product sales alongside
        inv = dict(out.get("inventory") or {})
        inv["mode_hint"] = "sales"
        out["inventory"] = inv
    return out


def stage_ids(process: dict[str, Any]) -> list[str]:
    return [s["id"] for s in (process.get("stages") or []) if isinstance(s, dict) and s.get("id")]


def can_transition(process: dict[str, Any], from_stage: str | None, to_stage: str) -> bool:
    """Validate stage move. Disabled/empty process → always allow (legacy)."""
    if not process or not process.get("enabled"):
        return True
    stages = set(stage_ids(process))
    if to_stage not in stages:
        return False
    if not from_stage:
        return to_stage == process.get("initial_stage") or to_stage in stages
    if from_stage == to_stage:
        return True
    allowed = (process.get("transitions") or {}).get(from_stage) or []
    return to_stage in allowed


def allowed_next_stages(process: dict[str, Any], stage: str | None) -> list[str]:
    if not process or not process.get("enabled"):
        return []
    if not stage:
        init = process.get("initial_stage")
        return [init] if init else stage_ids(process)[:1]
    return list((process.get("transitions") or {}).get(stage) or [])


def checklist_for_stage(process: dict[str, Any], stage: str | None) -> list[dict[str, Any]]:
    if not process or not stage:
        return []
    return list((process.get("checklists") or {}).get(stage) or [])


def automations_on_enter(process: dict[str, Any], stage: str | None) -> list[dict[str, Any]]:
    if not process or not stage or not process.get("enabled"):
        return []
    return [a for a in (process.get("automations") or []) if a.get("on_enter") == stage]


def job_status_for_stage(process: dict[str, Any], stage: str | None) -> str | None:
    if not stage:
        return None
    return (process.get("stage_status_map") or {}).get(stage)


def merge_checklist_state(
    template: list[dict[str, Any]],
    existing: dict[str, Any] | None,
) -> dict[str, Any]:
    """Checklist progress dict keyed by item id → bool."""
    state = dict(existing or {})
    for item in template:
        iid = item.get("id")
        if iid and iid not in state:
            state[iid] = False
    return state


def required_checklist_complete(
    template: list[dict[str, Any]],
    state: dict[str, Any] | None,
) -> bool:
    state = state or {}
    for item in template:
        if item.get("required") and not state.get(item.get("id")):
            return False
    return True
