"""Department-scoped report builder and preset storage."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta
from typing import Any

from services.services import AccountsService, ExpenseService, HRService, InvoiceService


def preset_path(org_id: int) -> str:
    os.makedirs("uploads", exist_ok=True)
    return os.path.join("uploads", f"dept_report_presets_org_{org_id}.json")


def load_presets(org_id: int) -> list[dict[str, Any]]:
    path = preset_path(org_id)
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f) or []
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_presets(org_id: int, items: list[dict[str, Any]]) -> None:
    with open(preset_path(org_id), "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2)


def _in_range(dt_val: Any, range_key: str) -> bool:
    if not dt_val:
        return range_key == "all"
    key = (range_key or "30d").strip().lower()
    if key == "all":
        return True
    try:
        if isinstance(dt_val, str):
            d = datetime.fromisoformat(dt_val.replace("Z", "")).date()
        elif hasattr(dt_val, "date"):
            d = dt_val.date()
        else:
            d = dt_val
    except Exception:
        return False
    today = date.today()
    if key == "today":
        return d == today
    if key == "7d":
        return d >= today - timedelta(days=7)
    return d >= today - timedelta(days=30)


def _dept_user_ids(hr: HRService | None, department_id: int | None) -> set[int] | None:
    """Flet accounts_view: filter by employee.user_id for the selected department.

    department_id=None → no filter (all). Empty set → unassigned / no matching users.
    """
    if department_id is None or not hr:
        return None
    employees = hr.get_employees(status=None) or []
    ids: set[int] = set()
    for e in employees:
        if int(getattr(e, "department_id", 0) or 0) != int(department_id):
            continue
        uid = getattr(e, "user_id", None)
        if uid is not None:
            ids.add(int(uid))
    return ids


def resolve_dept_scope(
    auth,
    hr: HRService | None,
    requested_dept: int | None,
) -> tuple[int | None, bool, int | None, str]:
    """Mirror Flet non-admin lock: admin may pick any/all; others forced to own dept.

    Returns (department_id|None for all, is_admin, my_dept_id, dept_label_hint).
    """
    role = str(getattr(getattr(auth, "current_user", None), "role", "") or "").lower()
    is_admin = role == "admin"
    my_dept_id: int | None = None
    if hr:
        current_uid = getattr(getattr(auth, "current_user", None), "id", None)
        employees = hr.get_employees(status=None) or []
        my_emp = next((e for e in employees if getattr(e, "user_id", None) == current_uid), None)
        if my_emp is not None and getattr(my_emp, "department_id", None) is not None:
            my_dept_id = int(my_emp.department_id)
    if is_admin:
        return requested_dept, True, my_dept_id, "all" if requested_dept is None else str(requested_dept)
    # Non-admin: lock to own department (or empty filter via sentinel -1 → no users)
    if my_dept_id is not None:
        return my_dept_id, False, my_dept_id, str(my_dept_id)
    # Unassigned — use impossible dept id so filter yields empty user set
    return -1, False, None, "unassigned"


class DepartmentReportService:
    def __init__(
        self,
        org_id: int,
        *,
        expenses: ExpenseService,
        invoices: InvoiceService,
        accounts: AccountsService,
        hr: HRService | None = None,
        currency: str = "TZS",
    ):
        self._org_id = org_id
        self._expenses = expenses
        self._invoices = invoices
        self._accounts = accounts
        self._hr = hr
        self._currency = currency

    def build_rows(
        self,
        category: str = "overview",
        range_key: str = "30d",
        department_id: int | None = None,
    ) -> list[list[str]]:
        cat = (category or "overview").lower()
        # department_id=-1 → unassigned (empty user set); None → all
        if department_id == -1:
            user_ids: set[int] | None = set()
        else:
            user_ids = _dept_user_ids(self._hr, department_id)
        header = ["Section", "Date", "Reference", "Party", "Category", "Details", "Amount"]
        rows: list[list[str]] = [header]

        def allowed(created_by: Any) -> bool:
            if user_ids is None:
                return True
            try:
                return int(created_by or 0) in user_ids
            except Exception:
                return False

        if cat in ("overview", "expenses"):
            page = self._expenses.get_page(page=1, page_size=500)
            items = getattr(page, "items", None) or (page.get("items", []) if isinstance(page, dict) else [])
            for item in items:
                if not allowed(getattr(item, "created_by", None)):
                    continue
                if not _in_range(getattr(item, "created_at", None), range_key):
                    continue
                rows.append([
                    "Expense",
                    str(getattr(item, "created_at", ""))[:10],
                    str(getattr(item, "id", "")),
                    "",
                    str(getattr(item, "category", "")),
                    str(getattr(item, "title", "")),
                    f"{self._currency}{float(getattr(item, 'amount', 0) or 0):,.2f}",
                ])

        if cat in ("overview", "invoices"):
            page = self._invoices.get_page(page=1, page_size=500)
            items = getattr(page, "items", None) or (page.get("items", []) if isinstance(page, dict) else [])
            for item in items:
                if not allowed(getattr(item, "created_by", None)):
                    continue
                if not _in_range(getattr(item, "created_at", None), range_key):
                    continue
                rows.append([
                    "Invoice",
                    str(getattr(item, "created_at", ""))[:10],
                    str(getattr(item, "invoice_number", "")),
                    str(getattr(item, "customer_name", "")),
                    "",
                    str(getattr(item, "status", "")),
                    f"{self._currency}{float(getattr(item, 'total', 0) or 0):,.2f}",
                ])

        if cat in ("overview", "bills"):
            bills = self._accounts.get_bills() or []
            for b in bills:
                if not _in_range(getattr(b, "due_date", None) or getattr(b, "created_at", None), range_key):
                    continue
                rows.append([
                    "Bill",
                    str(getattr(b, "due_date", "") or getattr(b, "created_at", ""))[:10],
                    str(getattr(b, "bill_number", "")),
                    str(getattr(b, "vendor_name", "")),
                    "",
                    str(getattr(b, "status", "")),
                    f"{self._currency}{float(getattr(b, 'amount', 0) or 0):,.2f}",
                ])

        if cat in ("overview", "budgets"):
            budgets = self._accounts.get_budgets() or []
            for b in budgets:
                rows.append([
                    "Budget",
                    str(getattr(b, "start_date", ""))[:10],
                    str(getattr(b, "name", "")),
                    "",
                    str(getattr(b, "category", "")),
                    str(getattr(b, "period", "")),
                    f"{self._currency}{float(getattr(b, 'amount', 0) or 0):,.2f}",
                ])

        return rows

    def preview(self, **kwargs) -> dict[str, Any]:
        rows = self.build_rows(**kwargs)
        stats = {"records": max(0, len(rows) - 1)}
        for r in rows[1:]:
            section = (r[0] or "").lower()
            try:
                amt = float(str(r[6]).replace(self._currency, "").replace(",", "") or 0)
            except Exception:
                amt = 0.0
            if section == "expense":
                stats["expense_total"] = stats.get("expense_total", 0) + amt
                stats["expense_count"] = stats.get("expense_count", 0) + 1
            elif section == "invoice":
                stats["invoice_total"] = stats.get("invoice_total", 0) + amt
                stats["invoice_count"] = stats.get("invoice_count", 0) + 1
            elif section == "bill":
                stats["bills_total"] = stats.get("bills_total", 0) + amt
                stats["bills_count"] = stats.get("bills_count", 0) + 1
        out: dict[str, Any] = {
            "headers": rows[0] if rows else [],
            "rows": rows[1:],
            "stats": stats,
        }
        if "scope" in kwargs:
            out["scope"] = kwargs["scope"]
        return out
