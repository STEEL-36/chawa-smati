"""ERP module licensing keys for SaaS plans (platform layer only — not tenant UI)."""

from __future__ import annotations

import json
from typing import Any

ERP_MODULES: tuple[str, ...] = (
    "sales",
    "inventory",
    "accounts",
    "crm",
    "hr",
    "payroll",
    "restaurant",
    "documents",
    "reports",
    "services",
)

MODULE_LABELS: dict[str, str] = {
    "sales": "Sales",
    "inventory": "Inventory",
    "accounts": "Accounts",
    "crm": "CRM",
    "hr": "HR",
    "payroll": "Payroll",
    "restaurant": "Restaurant",
    "documents": "Documents",
    "reports": "Reports",
    "services": "Services",
}

DEFAULT_MODULES_BY_PLAN: dict[str, list[str]] = {
    "starter": ["sales", "inventory", "documents", "reports"],
    "professional": [
        "sales",
        "inventory",
        "accounts",
        "crm",
        "hr",
        "documents",
        "reports",
    ],
    "enterprise": list(ERP_MODULES),
}


def parse_enabled_modules(raw: str | None, *, plan_code: str = "") -> list[str]:
    if raw and str(raw).strip():
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(m).strip().lower() for m in data if str(m).strip()]
        except json.JSONDecodeError:
            pass
    return list(DEFAULT_MODULES_BY_PLAN.get((plan_code or "").lower(), ERP_MODULES))


def modules_to_json(modules: list[str] | None) -> str:
    clean = [m.strip().lower() for m in (modules or []) if m.strip()]
    return json.dumps(clean)


def module_matrix(enabled: list[str]) -> dict[str, bool]:
    enabled_set = {m.lower() for m in enabled}
    return {m: m in enabled_set for m in ERP_MODULES}
