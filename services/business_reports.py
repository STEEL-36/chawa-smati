"""Flet Settings `show_reports` business-report engine — shared for FastAPI."""

from __future__ import annotations

import hashlib
import json
import os
import unicodedata
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import or_

from database.db import (
    DiscountRequestRow,
    ExpenseClaimRow,
    ExpenseRow,
    InventoryTransferRow,
    InvoiceRow,
    LeaveRequestRow,
    ProductRow,
    SaleRow,
    StaffDocumentRow,
    get_session,
)
from services.reporting import ReportingService, build_report_metadata, canonical_report_row
from services.services import (
    AuthService,
    HRService,
    InventoryService,
    SalesService,
    UserManagementService,
    _org_id,
)

REPORT_HEADERS = [
    "reference",
    "timestamp",
    "item",
    "status",
    "qty_in_stock",
    "initial_stock",
    "min_stock",
    "actor",
    "section",
    "type",
    "notes",
]

MODULE_LABELS = {
    "all": "Executive Summary",
    "operations": "Sales & Expense Activity",
    "finance": "Finance & Billing",
    "inventory": "Inventory Control",
    "hr": "HR & Approvals",
    "documents": "Document Register",
}

PRESETS_PATH = "uploads"


def _presets_path(org_id: int) -> str:
    os.makedirs(PRESETS_PATH, exist_ok=True)
    return os.path.join(PRESETS_PATH, f"report_presets_org_{org_id}.json")


def load_business_presets(org_id: int) -> list[dict[str, Any]]:
    path = _presets_path(org_id)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f) or []
    return data if isinstance(data, list) else []


def save_business_presets(org_id: int, presets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    with open(_presets_path(org_id), "w", encoding="utf-8") as f:
        json.dump(presets, f, indent=2)
    return presets


def _fmt_dt(dt: datetime | None) -> str:
    if not dt:
        return ""
    try:
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(dt)


def _in_range(dt_obj: datetime | None, mode: str) -> bool:
    if dt_obj is None:
        return False
    mode = (mode or "30d").strip().lower()
    today = date.today()
    d = dt_obj.date() if isinstance(dt_obj, datetime) else dt_obj
    if mode == "all":
        return True
    if mode == "today":
        return d == today
    if mode == "7d":
        return d >= (today - timedelta(days=7))
    return d >= (today - timedelta(days=30))


def _event_module(kind: str) -> str:
    k = (kind or "").strip().lower()
    if k == "invoice":
        return "finance"
    if k == "document":
        return "documents"
    if k == "inventory":
        return "inventory"
    if k in ("sale", "expense"):
        return "operations"
    return "operations"


def _audit_module(area: str) -> str:
    a = (area or "").strip().lower()
    if a == "transfer":
        return "inventory"
    if a in ("claim", "leave"):
        return "hr"
    if a == "discount":
        return "finance"
    return "operations"


def _inventory_ref_segment(label: str) -> str:
    t = unicodedata.normalize("NFKC", (label or "").strip()).casefold()
    return " ".join(t.split())


def _business_initials(business_name: str) -> str:
    raw = unicodedata.normalize("NFKC", (business_name or "").strip())
    if not raw:
        return "XX"
    letters: list[str] = []
    for t in raw.split():
        picked = False
        for c in t:
            if c.isalpha():
                letters.append(c.upper())
                picked = True
                break
        if not picked:
            for c in t:
                if c.isalnum():
                    letters.append(c.upper())
                    break
    return ("".join(letters)[:8] or "XX")


def _inventory_report_reference(*, business_name: str, item_name: str, created_at: datetime | None, product_id: int) -> str:
    initials = _business_initials(business_name)
    biz = _inventory_ref_segment(business_name)
    item = _inventory_ref_segment(str(item_name or ""))
    entered_iso = ""
    stamp = ""
    if created_at is not None:
        try:
            entered_iso = created_at.isoformat(sep=" ", timespec="seconds")
            stamp = created_at.strftime("%Y%m%d%H%M%S")
        except Exception:
            entered_iso = str(created_at)
    pid = max(0, int(product_id or 0))
    seed = "\x1f".join((biz, item, entered_iso, str(pid)))
    fp = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:6].upper()
    if stamp:
        return f"{initials}-{stamp}-{pid:05d}-{fp}"
    return f"{initials}-NODATE-{pid:05d}-{fp}"


class BusinessReportService:
    """Ports Flet `show_reports` filter/build/export data path."""

    def __init__(self, auth: AuthService):
        self._auth = auth
        self._hr = HRService(auth)
        self._inv = InventoryService(auth)
        self._sales = SalesService(self._inv, auth)
        self._users = UserManagementService(auth)
        self._reporting = ReportingService(auth)

    def pending_badges(self) -> dict[str, int]:
        return {
            "discounts": len(self._sales.get_discount_requests("pending")),
            "transfers": len(self._inv.list_pending_incoming_inventory_transfers()),
            "claims": len(self._hr.get_claims(status="draft")),
            "leaves": len(self._hr.get_leave_requests(status="pending")),
        }

    def _dept_context(self, requested_dept: str | None) -> dict[str, Any]:
        oid = _org_id(self._auth)
        role = str(getattr(self._auth.current_user, "role", "") or "").lower()
        is_admin = role == "admin"
        employees = self._hr.get_employees(status=None) or []
        dept_rows = self._hr.get_departments() or []
        dept_map = {d.id: d.name for d in dept_rows}
        current_uid = getattr(self._auth.current_user, "id", None)
        my_emp = next((e for e in employees if getattr(e, "user_id", None) == current_uid), None)
        my_dept_id = getattr(my_emp, "department_id", None) if my_emp else None
        if is_admin:
            dept = str(requested_dept or "all")
            allowed = {"all"} | {str(d.id) for d in dept_rows}
            if dept not in allowed:
                dept = "all"
        else:
            dept = str(my_dept_id) if my_dept_id else "unassigned"
        dept_user_ids_map: dict[int, set[int]] = {}
        for e in employees:
            did = getattr(e, "department_id", None)
            uid = getattr(e, "user_id", None)
            if did is None or uid is None:
                continue
            dept_user_ids_map.setdefault(int(did), set()).add(int(uid))
        all_users = self._users.get_all_users() if hasattr(self._users, "get_all_users") else []
        user_map = {u.id: u for u in (all_users or [])}

        def selected_uids() -> set[int] | None:
            if dept == "all":
                return None
            if dept == "unassigned":
                return set()
            if not dept.isdigit():
                return set()
            return set(dept_user_ids_map.get(int(dept), set()))

        def module_allowed(module_key: str) -> bool:
            if module_key == "all" or dept == "all":
                return True
            uids = selected_uids()
            if not uids:
                return False
            for uid in uids:
                u = user_map.get(uid)
                if not u:
                    continue
                mods = set(getattr(u, "allowed_modules", []) or [])
                if module_key == "operations" and ({"sales", "expenses"} & mods):
                    return True
                if module_key == "finance" and ("invoices" in mods or "accounts" in mods):
                    return True
                if module_key == "inventory" and "inventory" in mods:
                    return True
                if module_key == "hr" and "hr" in mods:
                    return True
                if module_key == "documents" and "documents" in mods:
                    return True
            return False

        modules = {k: v for k, v in MODULE_LABELS.items() if module_allowed(k)}
        if "all" not in modules:
            modules["all"] = MODULE_LABELS["all"]
        dept_options = [{"id": "all", "name": "All Departments"}] if is_admin else []
        if is_admin:
            dept_options += [{"id": str(d.id), "name": str(d.name or f"Department #{d.id}")} for d in dept_rows]
        else:
            dept_options = [{
                "id": dept,
                "name": dept_map.get(my_dept_id, "Unassigned Department") if my_dept_id else "Unassigned Department",
            }]
        dept_label = "All Departments"
        if dept == "unassigned":
            dept_label = "Unassigned Department"
        elif dept.isdigit():
            dept_label = dept_map.get(int(dept), "Department")
        return {
            "is_admin": is_admin,
            "dept": dept,
            "dept_label": dept_label,
            "dept_options": dept_options,
            "modules": modules,
            "selected_uids": selected_uids(),
            "employees": employees,
            "oid": oid,
        }

    def build(
        self,
        *,
        module: str = "all",
        range_key: str = "30d",
        dept: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        ctx = self._dept_context(dept)
        oid = ctx["oid"]
        mod = str(module or "all").strip().lower()
        if mod not in ctx["modules"]:
            mod = "all"
        range_key = str(range_key or "30d").strip().lower()
        profile = getattr(self._auth, "current_profile", None)
        workspace_name = str(getattr(profile, "business_name", None) or "").strip() or f"#{oid}"
        currency = str(getattr(profile, "currency", "") or "").strip()
        report_generated_at = datetime.now()

        with get_session() as db:
            sales_rows = (
                db.query(SaleRow).filter_by(organization_id=oid).order_by(SaleRow.created_at.desc()).limit(200).all()
            )
            expense_rows = (
                db.query(ExpenseRow).filter_by(organization_id=oid).order_by(ExpenseRow.created_at.desc()).limit(200).all()
            )
            inv_rows = (
                db.query(InvoiceRow).filter_by(organization_id=oid).order_by(InvoiceRow.created_at.desc()).limit(200).all()
            )
            product_rows = db.query(ProductRow).filter_by(organization_id=oid).order_by(ProductRow.name.asc()).all()
            doc_rows = (
                db.query(StaffDocumentRow)
                .filter_by(organization_id=oid)
                .order_by(StaffDocumentRow.created_at.desc())
                .limit(200)
                .all()
            )
            claim_rows = (
                db.query(ExpenseClaimRow)
                .filter_by(organization_id=oid)
                .order_by(ExpenseClaimRow.created_at.desc())
                .limit(200)
                .all()
            )
            leave_rows = (
                db.query(LeaveRequestRow)
                .filter_by(organization_id=oid)
                .order_by(LeaveRequestRow.created_at.desc())
                .limit(200)
                .all()
            )
            disc_rows = (
                db.query(DiscountRequestRow)
                .filter_by(organization_id=oid)
                .order_by(DiscountRequestRow.created_at.desc())
                .limit(200)
                .all()
            )
            xfer_rows = (
                db.query(InventoryTransferRow)
                .filter(
                    or_(
                        InventoryTransferRow.from_organization_id == oid,
                        InventoryTransferRow.to_organization_id == oid,
                    )
                )
                .order_by(InventoryTransferRow.created_at.desc())
                .limit(200)
                .all()
            )

        events: list[tuple] = []
        for r in sales_rows:
            events.append((r.created_at, "Sale", f"{r.product_name} x{r.quantity}", getattr(r, "created_by", None)))
        for r in expense_rows:
            events.append((r.created_at, "Expense", f"{r.title} ({r.amount:,.2f})", getattr(r, "created_by", None)))
        for r in inv_rows:
            events.append((r.created_at, "Invoice", f"{r.invoice_number} • {r.status}", getattr(r, "created_by", None)))
        for r in doc_rows:
            events.append((r.created_at, "Document", f"{r.title} • {r.status}", getattr(r, "uploaded_by", None)))
        for p in product_rows or []:
            pid = int(getattr(p, "id", 0) or 0)
            qty_now = int(getattr(p, "stock", 0) or 0)
            min_stock = int(getattr(p, "min_stock", 0) or 0)
            initial_stock = int(getattr(p, "initial_stock", qty_now) or 0)
            status = "OUT" if qty_now <= 0 else ("LOW" if qty_now <= min_stock else "OK")
            created_raw = getattr(p, "created_at", None)
            item_nm = str(getattr(p, "name", "Item") or "Item")
            events.append(
                (
                    report_generated_at,
                    "Inventory",
                    {
                        "reference": _inventory_report_reference(
                            business_name=workspace_name,
                            item_name=item_nm,
                            created_at=created_raw,
                            product_id=pid,
                        ),
                        "item": item_nm,
                        "qty_in_stock": qty_now,
                        "initial_stock": initial_stock,
                        "min_stock": min_stock,
                        "status": status,
                        "actor": "System",
                        "notes": _fmt_dt(created_raw) or "—",
                    },
                    "system",
                )
            )
        events.sort(key=lambda x: x[0] or datetime.min, reverse=True)

        employees = ctx["employees"]
        audits: list[tuple] = []
        for r in disc_rows:
            st = (r.status or "").strip().lower()
            if st in ("approved", "rejected"):
                audits.append((r.created_at, "Discount", st.title(), r.approved_by, f"{r.product_name} x{r.quantity}", getattr(r, "requested_by", None)))
        for r in claim_rows:
            st = (r.status or "").strip().lower()
            if st in ("approved", "rejected"):
                claimant_uid = next(
                    (getattr(e, "user_id", None) for e in employees if getattr(e, "id", None) == getattr(r, "employee_id", None)),
                    None,
                )
                audits.append((r.created_at, "Claim", st.title(), r.approved_by, r.title, claimant_uid))
        for r in leave_rows:
            st = (r.status or "").strip().lower()
            if st in ("approved", "rejected"):
                requester_uid = next(
                    (getattr(e, "user_id", None) for e in employees if getattr(e, "id", None) == getattr(r, "employee_id", None)),
                    None,
                )
                audits.append((r.created_at, "Leave", st.title(), r.approved_by, f"Emp #{r.employee_id}", requester_uid))
        for r in xfer_rows:
            st = (r.status or "").strip().lower()
            if st in ("approved", "rejected", "cancelled"):
                audits.append((r.approved_at or r.created_at, "Transfer", st.title(), r.approved_by, f"#{r.id}", getattr(r, "created_by", None)))
        audits.sort(key=lambda x: x[0] or datetime.min, reverse=True)

        dept_uids = ctx["selected_uids"]

        def actor_ok(uid) -> bool:
            if dept_uids is None:
                return True
            if uid in (None, "system"):
                return True  # inventory system rows always visible in inventory module
            try:
                return int(uid) in dept_uids
            except Exception:
                return False

        filtered_events = []
        for dt, kind, msg, actor_uid in events:
            if not _in_range(dt, range_key):
                continue
            if mod != "all" and _event_module(kind) != mod:
                continue
            if str(kind).lower() != "inventory" and not actor_ok(actor_uid):
                continue
            if str(kind).lower() == "inventory" and mod not in ("all", "inventory"):
                continue
            filtered_events.append((dt, kind, msg, actor_uid))

        filtered_transfers = []
        if mod in ("all", "inventory"):
            for r in xfer_rows:
                if not _in_range(r.created_at, range_key):
                    continue
                if not actor_ok(getattr(r, "created_by", None)):
                    continue
                filtered_transfers.append(r)

        filtered_audits = []
        for dt, area, decision, approver, subject, actor_uid in audits:
            if not _in_range(dt, range_key):
                continue
            if mod != "all" and _audit_module(area) != mod:
                continue
            if not actor_ok(actor_uid) and not actor_ok(approver):
                continue
            filtered_audits.append((dt, area, decision, approver, subject, actor_uid))

        analytics: list[dict] = []
        for dt, kind, msg, actor_uid in filtered_events:
            payload = msg if isinstance(msg, dict) else {}
            k = str(kind or "").strip().lower()
            analytics.append(
                canonical_report_row(
                    report_family="business",
                    report_type=mod,
                    report_name="Business Report",
                    workspace_id=oid,
                    workspace_name=workspace_name,
                    department_name=ctx["dept_label"],
                    source_module=_event_module(kind),
                    record_type=k,
                    reference=payload.get("reference", "") if k == "inventory" else "",
                    event_timestamp=dt,
                    actor_user_id=actor_uid if actor_uid != "system" else None,
                    actor_name=str(payload.get("actor", "")) if k == "inventory" else (f"user #{actor_uid}" if actor_uid else ""),
                    status=str(payload.get("status", "")) if k == "inventory" else "",
                    category=str(kind or ""),
                    currency=currency,
                    item_name=str(payload.get("item", "")) if k == "inventory" else "",
                    qty_in_stock=payload.get("qty_in_stock") if k == "inventory" else None,
                    initial_stock=payload.get("initial_stock") if k == "inventory" else None,
                    min_stock=payload.get("min_stock") if k == "inventory" else None,
                    notes=str(payload.get("notes", "")) if k == "inventory" else str(msg or ""),
                )
            )
        for r in filtered_transfers:
            analytics.append(
                canonical_report_row(
                    report_family="business",
                    report_type=mod,
                    report_name="Business Report",
                    workspace_id=oid,
                    workspace_name=workspace_name,
                    department_name=ctx["dept_label"],
                    source_module="inventory",
                    record_type="transfer",
                    record_id=getattr(r, "id", None),
                    reference=f"TRF-{int(getattr(r, 'id', 0) or 0):05d}",
                    event_timestamp=getattr(r, "created_at", None),
                    actor_user_id=getattr(r, "created_by", None),
                    actor_name=f"user #{getattr(r, 'created_by', '')}" if getattr(r, "created_by", None) else "",
                    status=(getattr(r, "status", "") or "").title(),
                    category="Inventory Transfer",
                    currency=currency,
                    notes=f"from {getattr(r, 'from_organization_id', '')} to {getattr(r, 'to_organization_id', '')}",
                )
            )
        for dt, area, decision, approver, subject, actor_uid in filtered_audits:
            analytics.append(
                canonical_report_row(
                    report_family="business",
                    report_type=mod,
                    report_name="Business Report",
                    workspace_id=oid,
                    workspace_name=workspace_name,
                    department_name=ctx["dept_label"],
                    source_module=_audit_module(area),
                    record_type=str(area or "").strip().lower(),
                    event_timestamp=dt,
                    actor_user_id=actor_uid,
                    actor_name=f"user #{actor_uid}" if actor_uid else "",
                    owner_name=f"user #{approver}" if approver else "",
                    status=str(decision or ""),
                    category="Approval Audit",
                    currency=currency,
                    notes=str(subject or ""),
                )
            )

        def _analytics_dt(value):
            if isinstance(value, datetime):
                return value
            if isinstance(value, str) and value:
                try:
                    return datetime.fromisoformat(value.replace("Z", "+00:00")[:19])
                except Exception:
                    return None
            return None

        analytics.sort(key=lambda r: _analytics_dt(r.get("event_timestamp")) or datetime.min, reverse=True)

        grid = [list(REPORT_HEADERS)]
        for row in analytics:
            rec_type = str(row.get("record_type", "") or "").strip().lower()
            src = str(row.get("source_module", "") or "").strip().lower()
            ts_val = _analytics_dt(row.get("event_timestamp"))
            ts = _fmt_dt(ts_val) if ts_val else str(row.get("event_timestamp", "") or "")
            section = (
                "audit"
                if str(row.get("category", "")).strip().lower() == "approval audit"
                else ("transfer" if rec_type == "transfer" else "activity")
            )
            grid.append(
                [
                    str(row.get("reference", "") or ""),
                    ts,
                    str(row.get("item_name", "") or ""),
                    str(row.get("status", "") or ""),
                    row.get("qty_in_stock", "") if row.get("qty_in_stock", None) is not None else "",
                    row.get("initial_stock", "") if row.get("initial_stock", None) is not None else "",
                    row.get("min_stock", "") if row.get("min_stock", None) is not None else "",
                    str(row.get("actor_name", "") or row.get("owner_name", "") or ""),
                    section,
                    rec_type.title() if rec_type else src.title(),
                    str(row.get("notes", "") or ""),
                ]
            )

        page = max(1, int(page or 1))
        page_size = max(1, min(int(page_size or 25), 200))
        body = grid[1:]
        total = len(body)
        start = (page - 1) * page_size
        page_rows = [grid[0]] + body[start : start + page_size]
        by_type: dict[str, int] = {}
        for row in analytics:
            key = str(row.get("record_type", "") or "unknown")
            by_type[key] = by_type.get(key, 0) + 1

        return {
            "module": mod,
            "module_label": MODULE_LABELS.get(mod, mod),
            "range": range_key,
            "dept": ctx["dept"],
            "dept_label": ctx["dept_label"],
            "dept_options": ctx["dept_options"],
            "modules": [{"id": k, "label": v} for k, v in ctx["modules"].items()],
            "is_admin": ctx["is_admin"],
            "headers": REPORT_HEADERS,
            "grid": grid,
            "page_rows": page_rows,
            "analytics": analytics,
            "stats": {
                "activity": len(filtered_events),
                "transfers": len(filtered_transfers),
                "audits": len(filtered_audits),
                "rows": total,
                "by_record_type": by_type,
            },
            "pending": self.pending_badges(),
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": max(1, (total + page_size - 1) // page_size),
            "workspace_name": workspace_name,
        }

    def persist_and_export_meta(self, built: dict[str, Any], export_format: str) -> int:
        metadata = build_report_metadata(
            self._auth,
            report_family="business",
            report_type=str(built.get("module") or "all"),
            report_name=str(built.get("module_label") or "Business Report"),
            export_format=export_format,
        )
        metadata["filters"] = {
            "module": built.get("module"),
            "range": built.get("range"),
            "department": built.get("dept"),
        }
        metadata["summary"] = built.get("stats") or {}
        return self._reporting.persist_report(metadata, built.get("analytics") or [])
