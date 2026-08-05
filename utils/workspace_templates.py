"""
Industry template packs for Adaptive Workspace.

Extends (does not replace) workspace mode / inventory_mode / services.* flags.
Existing tenants with no workspace config resolve to RETAIL_PACK (identical labels/nav).
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

# Canonical label keys — UI looks these up; missing key → English default.
DEFAULT_TERMINOLOGY: dict[str, str] = {
    "customer": "Customer",
    "customer_plural": "Customers",
    "job_card": "Job Card",
    "job_card_plural": "Job Cards",
    "product": "Product",
    "product_plural": "Products",
    "service": "Service",
    "service_plural": "Services",
    "inventory": "Inventory",
    "technician": "Staff",
    "appointment": "Appointment",
    "invoice": "Invoice",
    "sale": "Sale",
    "project": "Project",
    "quote": "Quote",
}

# Retail pack = empty overrides → identical UX for legacy tenants.
RETAIL_PACK: dict[str, Any] = {
    "terminology": {},
    "nav": {
        "hide": [],
        "order_boost": [],  # module keys to move earlier
        "labels": {},  # module → display label override
    },
    "dashboard": {
        "priority": ["margin", "avg_order", "stock", "sales_count", "expenses_count"],
        "hide_widgets": [],
        "emphasis": "retail",
    },
    "reports": {
        "default_focus": "inventory",
        "emphasis": ["inventory", "sales", "financial"],
    },
    "workflow": {
        "prefer_service_products": False,
        "mixed_invoicing": True,
        "show_warehouse_complexity": True,
        "show_purchasing_widgets": True,
        "commission_hint": False,
    },
    "recommendations": [
        "Use Inventory for stocked goods sold to customers.",
        "POS and invoices deduct stock for storable products.",
    ],
    "document_types": ["invoice", "receipt"],
    "feature_flags": {"catalog": False, "job_cards": False, "appointments": False, "recurring": False},
    "inventory_mode": "sales",
}


def _pack(
    *,
    terminology: dict[str, str] | None = None,
    nav_hide: list[str] | None = None,
    nav_boost: list[str] | None = None,
    nav_labels: dict[str, str] | None = None,
    dashboard_priority: list[str] | None = None,
    dashboard_hide: list[str] | None = None,
    dashboard_emphasis: str = "service",
    reports_focus: str = "revenue",
    reports_emphasis: list[str] | None = None,
    workflow: dict[str, Any] | None = None,
    recommendations: list[str] | None = None,
    document_types: list[str] | None = None,
    feature_flags: dict[str, bool] | None = None,
    inventory_mode: str = "internal",
) -> dict[str, Any]:
    base = deepcopy(RETAIL_PACK)
    base["terminology"] = terminology or {}
    base["nav"] = {
        "hide": nav_hide or [],
        "order_boost": nav_boost or [],
        "labels": nav_labels or {},
    }
    base["dashboard"] = {
        "priority": dashboard_priority
        or ["sales_count", "margin", "avg_order", "expenses_count", "stock"],
        "hide_widgets": dashboard_hide or [],
        "emphasis": dashboard_emphasis,
    }
    base["reports"] = {
        "default_focus": reports_focus,
        "emphasis": reports_emphasis or ["revenue", "sales", "financial"],
    }
    base["workflow"] = {**base["workflow"], **(workflow or {})}
    base["recommendations"] = recommendations or []
    base["document_types"] = document_types or ["invoice"]
    base["feature_flags"] = {
        "catalog": True,
        "job_cards": False,
        "appointments": False,
        "recurring": False,
        **(feature_flags or {}),
    }
    base["inventory_mode"] = inventory_mode
    return base


INDUSTRY_PACKS: dict[str, dict[str, Any]] = {
    "garage": _pack(
        terminology={
            "customer": "Vehicle Owner",
            "customer_plural": "Vehicle Owners",
            "job_card": "Repair Order",
            "job_card_plural": "Repair Orders",
            "product": "Part",
            "product_plural": "Parts",
            "service": "Labour",
            "service_plural": "Labour Services",
            "inventory": "Parts Inventory",
            "technician": "Technician",
            "appointment": "Booking",
        },
        nav_hide=[],
        nav_boost=["services", "crm", "invoices", "inventory"],
        nav_labels={"services": "Job Cards", "crm": "Customers & Vehicles", "inventory": "Parts"},
        dashboard_priority=["sales_count", "margin", "avg_order", "stock", "expenses_count"],
        dashboard_emphasis="garage",
        reports_focus="jobs",
        reports_emphasis=["revenue", "jobs", "inventory", "financial"],
        workflow={
            "prefer_service_products": True,
            "mixed_invoicing": True,
            "show_warehouse_complexity": False,
            "show_purchasing_widgets": False,
            "commission_hint": False,
            "internal_consumption": True,
            "future_modules": ["vehicles", "appointments", "service_packages"],
        },
        recommendations=[
            "Create labour as service products and parts as storable products.",
            "Use Job Cards for repair work; invoice with mixed parts + labour.",
            "Parts Inventory supports internal consumption for jobs.",
            "Vehicles & Appointments modules are planned — use CRM notes for vehicle details today.",
        ],
        document_types=["invoice", "job_card", "quote"],
        feature_flags={"catalog": True, "job_cards": True, "appointments": False},
        inventory_mode="internal",
    ),
    "salon": _pack(
        terminology={
            "customer": "Client",
            "customer_plural": "Clients",
            "job_card": "Service Ticket",
            "job_card_plural": "Service Tickets",
            "product": "Retail Product",
            "product_plural": "Retail Products",
            "service": "Treatment",
            "service_plural": "Treatments",
            "inventory": "Salon Supplies",
            "technician": "Stylist",
            "appointment": "Appointment",
        },
        nav_boost=["crm", "sales", "services", "inventory"],
        nav_labels={"crm": "Clients", "services": "Service Tickets", "inventory": "Supplies"},
        dashboard_priority=["sales_count", "avg_order", "margin", "expenses_count", "stock"],
        dashboard_emphasis="salon",
        reports_focus="revenue",
        reports_emphasis=["revenue", "sales", "financial"],
        workflow={
            "prefer_service_products": True,
            "mixed_invoicing": True,
            "show_warehouse_complexity": False,
            "show_purchasing_widgets": False,
            "commission_hint": True,
            "internal_consumption": True,
            "future_modules": ["appointments", "service_packages", "commissions"],
        },
        recommendations=[
            "Book treatments as services; keep dyes/shampoo as internal supplies.",
            "Commission support: track stylist on invoice notes until commissions module ships.",
            "Appointments module is planned — use CRM activities for bookings today.",
        ],
        document_types=["invoice", "receipt"],
        feature_flags={"catalog": True, "job_cards": True},
        inventory_mode="internal",
    ),
    "printing_branding": _pack(
        terminology={
            "customer": "Client",
            "customer_plural": "Clients",
            "job_card": "Production Job",
            "job_card_plural": "Production Jobs",
            "product": "Material",
            "product_plural": "Materials",
            "service": "Print Job",
            "service_plural": "Print Jobs",
            "inventory": "Materials Store",
            "quote": "Quotation",
        },
        nav_boost=["invoices", "services", "inventory", "crm"],
        nav_labels={"services": "Production Jobs", "inventory": "Materials", "invoices": "Quotes & Invoices"},
        dashboard_priority=["sales_count", "margin", "stock", "avg_order", "expenses_count"],
        dashboard_emphasis="printing",
        reports_focus="jobs",
        reports_emphasis=["revenue", "jobs", "inventory", "financial"],
        workflow={
            "prefer_service_products": True,
            "mixed_invoicing": True,
            "show_warehouse_complexity": False,
            "show_purchasing_widgets": True,
            "internal_consumption": True,
            "future_modules": ["artwork_approval", "deliveries"],
        },
        recommendations=[
            "Sell finished print services; consume vinyl/ink from Materials via service BOM.",
            "Use quotations (invoice drafts) before production.",
            "Production Jobs map to Job Cards today.",
        ],
        document_types=["quote", "invoice", "job_card"],
        feature_flags={"catalog": True, "job_cards": True},
        inventory_mode="internal",
    ),
    "hospital": _pack(
        terminology={
            "customer": "Patient",
            "customer_plural": "Patients",
            "job_card": "Treatment",
            "job_card_plural": "Treatments",
            "product": "Pharmacy Item",
            "product_plural": "Pharmacy Items",
            "service": "Procedure",
            "service_plural": "Procedures",
            "inventory": "Pharmacy / Stores",
            "technician": "Doctor",
            "appointment": "Appointment",
        },
        nav_boost=["crm", "invoices", "inventory", "sales"],
        nav_labels={"crm": "Patients", "inventory": "Pharmacy", "sales": "Billing"},
        dashboard_priority=["sales_count", "margin", "avg_order", "stock", "expenses_count"],
        dashboard_emphasis="healthcare",
        reports_focus="revenue",
        reports_emphasis=["revenue", "financial", "inventory"],
        workflow={
            "prefer_service_products": True,
            "mixed_invoicing": True,
            "show_warehouse_complexity": False,
            "show_purchasing_widgets": True,
            "internal_consumption": True,
            "future_modules": ["appointments", "medical_records", "doctors"],
        },
        recommendations=[
            "Patients live in CRM today; rename is cosmetic only.",
            "Pharmacy stock supports treatment delivery (internal consumption).",
            "Medical records & appointments are planned placeholders.",
        ],
        document_types=["invoice", "receipt"],
        feature_flags={"catalog": True, "job_cards": False},
        inventory_mode="internal",
    ),
    "software_company": _pack(
        terminology={
            "customer": "Client",
            "customer_plural": "Clients",
            "job_card": "Work Order",
            "product": "Deliverable",
            "service": "Service",
            "service_plural": "Services",
            "inventory": "Inventory",
            "project": "Project",
        },
        nav_hide=["inventory"],
        nav_boost=["crm", "invoices", "sales"],
        nav_labels={"crm": "Clients & Projects"},
        dashboard_priority=["sales_count", "margin", "avg_order", "expenses_count", "stock"],
        dashboard_hide=["stock"],
        dashboard_emphasis="software",
        reports_focus="revenue",
        reports_emphasis=["revenue", "crm", "financial"],
        workflow={
            "prefer_service_products": True,
            "mixed_invoicing": False,
            "show_warehouse_complexity": False,
            "show_purchasing_widgets": False,
            "future_modules": ["projects", "tasks", "time_tracking", "subscriptions"],
        },
        recommendations=[
            "Inventory is hidden unless you enable Sales inventory mode.",
            "Projects & time tracking are planned — use CRM opportunities and invoice lines today.",
        ],
        document_types=["invoice", "quote"],
        feature_flags={"catalog": True, "job_cards": False, "recurring": False},
        inventory_mode="none",
    ),
    "consultancy": _pack(
        terminology={
            "customer": "Client",
            "customer_plural": "Clients",
            "service": "Service",
            "service_plural": "Services",
            "project": "Project",
            "appointment": "Meeting",
        },
        nav_hide=["inventory"],
        nav_boost=["crm", "invoices", "sales"],
        nav_labels={"crm": "Clients & Projects"},
        dashboard_priority=["sales_count", "margin", "avg_order", "expenses_count", "stock"],
        dashboard_hide=["stock"],
        dashboard_emphasis="consultancy",
        reports_focus="revenue",
        reports_emphasis=["revenue", "crm", "financial"],
        workflow={
            "prefer_service_products": True,
            "mixed_invoicing": False,
            "show_warehouse_complexity": False,
            "show_purchasing_widgets": False,
            "future_modules": ["projects", "meetings", "time_tracking"],
        },
        recommendations=[
            "No inventory by default.",
            "Bill consulting as service products; track clients in CRM.",
        ],
        document_types=["invoice", "quote"],
        feature_flags={"catalog": True, "job_cards": False},
        inventory_mode="none",
    ),
    "telecommunications_isp": _pack(
        terminology={
            "customer": "Subscriber",
            "customer_plural": "Subscribers",
            "job_card": "Installation",
            "job_card_plural": "Installations",
            "product": "Equipment",
            "product_plural": "Equipment",
            "service": "Connectivity Plan",
            "inventory": "Equipment Store",
            "technician": "Field Tech",
        },
        nav_boost=["crm", "services", "inventory", "invoices"],
        nav_labels={"crm": "Subscribers", "services": "Installations", "inventory": "Equipment"},
        dashboard_priority=["sales_count", "margin", "avg_order", "stock", "expenses_count"],
        dashboard_emphasis="isp",
        reports_focus="revenue",
        reports_emphasis=["revenue", "jobs", "inventory", "financial"],
        workflow={
            "prefer_service_products": True,
            "mixed_invoicing": True,
            "show_warehouse_complexity": False,
            "show_purchasing_widgets": True,
            "internal_consumption": True,
            "future_modules": ["subscriptions", "recurring_billing", "field_service"],
        },
        recommendations=[
            "Sell connectivity as services; manage routers/cables as equipment inventory.",
            "Enable recurring flag when subscriptions billing ships.",
            "Installations map to Job Cards.",
        ],
        document_types=["invoice", "job_card"],
        feature_flags={"catalog": True, "job_cards": True, "recurring": False, "field_service": False},
        inventory_mode="internal",
    ),
    "spa": None,
    "cleaning_company": None,
    "photography": None,
    "maintenance": None,
    "construction": None,
    "law_firm": None,
    "marketing_agency": None,
    "accounting_firm": None,
    "hotel": None,
    "education": None,
    "other": _pack(
        terminology={"customer": "Customer"},
        nav_boost=["sales", "invoices", "crm"],
        feature_flags={"catalog": True, "job_cards": False},
        inventory_mode="internal",
        recommendations=["Adjust Workspace settings to fine-tune inventory mode and flags."],
    ),
}

# Clones / aliases
INDUSTRY_PACKS["dental_clinic"] = deepcopy(INDUSTRY_PACKS["hospital"])
INDUSTRY_PACKS["dental_clinic"]["terminology"]["technician"] = "Dentist"
INDUSTRY_PACKS["dental_clinic"]["recommendations"] = [
    "Patients are CRM contacts with dental terminology.",
    "Pharmacy/supplies support chair-side treatments.",
]

INDUSTRY_PACKS["medical_laboratory"] = deepcopy(INDUSTRY_PACKS["hospital"])
INDUSTRY_PACKS["medical_laboratory"]["terminology"].update({
    "customer": "Patient",
    "service": "Lab Test",
    "service_plural": "Lab Tests",
    "inventory": "Reagents & Supplies",
})

INDUSTRY_PACKS["spa"] = deepcopy(INDUSTRY_PACKS["salon"])
INDUSTRY_PACKS["spa"]["terminology"]["technician"] = "Therapist"

for _alias, _src in (
    ("maintenance", "garage"),
    ("construction", "garage"),
    ("cleaning_company", "maintenance"),
    ("photography", "printing_branding"),
    ("law_firm", "consultancy"),
    ("marketing_agency", "consultancy"),
    ("accounting_firm", "consultancy"),
    ("hotel", "hospital"),
    ("education", "consultancy"),
):
    if INDUSTRY_PACKS.get(_alias) is None and INDUSTRY_PACKS.get(_src):
        INDUSTRY_PACKS[_alias] = deepcopy(INDUSTRY_PACKS[_src])

# hotel / education tweaks (education keeps light inventory for school supplies)
INDUSTRY_PACKS["hotel"]["terminology"] = {
    **INDUSTRY_PACKS["hotel"]["terminology"],
    "customer": "Guest",
    "customer_plural": "Guests",
}
INDUSTRY_PACKS["education"]["terminology"] = {
    **DEFAULT_TERMINOLOGY,
    "customer": "Student",
    "customer_plural": "Students",
    "service": "Course",
}
INDUSTRY_PACKS["education"]["inventory_mode"] = "internal"
INDUSTRY_PACKS["education"]["nav"]["hide"] = []
INDUSTRY_PACKS["education"]["feature_flags"] = {"catalog": True, "job_cards": False}


def resolve_industry_pack(industry: str | None, mode: str = "retail") -> dict[str, Any]:
    """Full UI/workflow pack. Retail / missing industry → RETAIL_PACK (legacy identical)."""
    mode = (mode or "retail").strip().lower()
    if mode == "retail" or not industry:
        return deepcopy(RETAIL_PACK)
    key = str(industry).strip().lower()
    pack = INDUSTRY_PACKS.get(key)
    if not pack:
        pack = INDUSTRY_PACKS.get("other") or RETAIL_PACK
    out = deepcopy(pack)
    if mode == "hybrid":
        # Hybrid sells stocked products + services: sales inventory posture, show stock widgets.
        out["inventory_mode"] = "sales"
        out["nav"]["hide"] = [h for h in out["nav"].get("hide", []) if h != "inventory"]
        prior_labels = dict(out.get("nav", {}).get("labels") or {})
        prior_terms = dict(out.get("terminology") or {})
        materials_label = str(
            prior_labels.get("inventory")
            or prior_terms.get("inventory")
            or "Materials"
        )
        if materials_label in ("Inventory", "Products", "Product"):
            materials_label = "Materials"
        # Keep industry service labels, but restore retail inventory naming for sellable stock.
        terms = dict(prior_terms)
        for key in ("inventory", "product", "product_plural"):
            terms[key] = DEFAULT_TERMINOLOGY[key]
        terms["materials"] = materials_label
        out["terminology"] = terms
        labels = dict(prior_labels)
        labels["inventory"] = "Inventory"
        labels["materials"] = materials_label
        out["nav"]["labels"] = labels
        # Hybrid still uses BOM/materials for services when catalog is on, but stock sales are primary.
        wf = dict(out.get("workflow") or {})
        wf["mixed_invoicing"] = True
        wf["split_stock_nav"] = True
        out["workflow"] = wf
        out["dashboard"]["hide_widgets"] = [
            w for w in out["dashboard"].get("hide_widgets", []) if w != "stock"
        ]
        flags = dict(out.get("feature_flags") or {})
        flags["catalog"] = True
        out["feature_flags"] = flags
    return out


def merged_terminology(pack: dict[str, Any]) -> dict[str, str]:
    terms = dict(DEFAULT_TERMINOLOGY)
    terms.update(pack.get("terminology") or {})
    return terms
