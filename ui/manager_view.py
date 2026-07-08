from __future__ import annotations

from datetime import date, datetime
import json
import os
from typing import Callable

import flet as ft

from database.db import InvoiceRow, get_session
from services.services import (
    AccountsService,
    AuthService,
    ClaimRoutingService,
    CompanyLogoService,
    ExpenseLimitService,
    HRService,
    InventoryService,
    SalesService,
    UserManagementService,
)
from ui.settings_view import build_settings
from ui.theme import (
    AMBER,
    BLUE,
    GREEN,
    PRIMARY,
    RED,
    P,
    card,
    divider,
    field,
    page_header,
    panel,
    popup_menu_button,
    popup_menu_item,
    section_title,
    status_badge,
    themed_dropdown,
)
from ui.timezone_utils import format_datetime_for_auth, format_now, timezone_label


def build_manager_hub(
    auth: AuthService,
    sales_svc: SalesService,
    inv_svc: InventoryService,
    hr_svc: HRService,
    user_svc: UserManagementService,
    logo_svc: CompanyLogoService,
    routing_svc: ClaimRoutingService,
    limit_svc: ExpenseLimitService,
    accounts_svc: AccountsService,
    page: ft.Page,
    currency_symbol: str = "$",
    *,
    on_navigate: Callable[..., None] | None = None,
) -> ft.Control:
    user = auth.current_user
    uid = getattr(user, "id", None)
    uname = getattr(user, "full_name", "Manager")
    oid = auth.organization_id or 0

    err_t = ft.Text("", color=RED, size=12, no_wrap=False)
    ok_t = ft.Text("", color=GREEN, size=12, no_wrap=False)
    reject_reason_f = field(
        "Rejection reason (required for Reject)",
        "Policy / budget / risk / missing evidence",
        expand=False,
    )
    reject_reason_f.dense = True
    reject_reason_f.min_lines = 1
    reject_reason_f.max_lines = 2
    reject_reason_f.height = None

    queue_state = {"kind": "all", "priority": "all", "owner": "all"}
    escalation_state = {"auto": True}
    queue_filter_host = ft.Column(spacing=8, tight=True)
    queue_meta = ft.Text("", size=12, color=P("muted"), weight=ft.FontWeight.W_500)
    alerts_host = ft.Container()
    kpi_row_host = ft.Container()

    approvals_col = ft.Column(spacing=8, tight=True)
    low_stock_col = ft.Column(spacing=6)
    overdue_col = ft.Column(spacing=6)
    staffing_col = ft.Column(spacing=6)
    decision_log_col = ft.Column(spacing=6)
    handover_log_col = ft.Column(spacing=6)
    checklist_col = ft.Column(spacing=6)

    handover_note = ft.TextField(
        label="Shift handover note",
        hint_text="Outstanding issues, risks, and next-shift priorities",
        min_lines=2,
        max_lines=4,
        dense=True,
        border_color=P("border"),
        focused_border_color=P("primary"),
        bgcolor=P("surface"),
        color=P("text"),
        label_style=ft.TextStyle(color=P("muted")),
    )

    checklist_labels = [
        "Critical approvals reviewed",
        "SLA breaches escalated",
        "Low stock exceptions reviewed",
        "Overdue receivables follow-up initiated",
        "Team leave/claims backlog triaged",
    ]
    checklist_boxes: list[ft.Checkbox] = []

    metrics_cache = {
        "queue_total": 0,
        "sla24": 0,
        "sla72": 0,
        "low_stock": 0,
        "overdue": 0,
        "leave_pending": 0,
        "claim_pending": 0,
    }

    _TYPE_CHIP = {
        "discount": ("Sales", AMBER),
        "transfer": ("Stock", BLUE),
        "claim": ("Expense", P("primary")),
        "leave": ("Leave", GREEN),
    }

    def _store_path() -> str:
        os.makedirs("uploads", exist_ok=True)
        return os.path.join("uploads", f"manager_ops_org_{oid}.json")

    def _load_store() -> dict:
        path = _store_path()
        if not os.path.exists(path):
            return {"checklist": {}, "handover_log": [], "decision_log": [], "assignments": {}}
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                raw.setdefault("checklist", {})
                raw.setdefault("handover_log", [])
                raw.setdefault("decision_log", [])
                raw.setdefault("assignments", {})
                return raw
            return {"checklist": {}, "handover_log": [], "decision_log": [], "assignments": {}}
        except Exception:
            return {"checklist": {}, "handover_log": [], "decision_log": [], "assignments": {}}

    def _save_store(data: dict) -> None:
        with open(_store_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _log_decision(kind: str, label: str, decision: str, reason: str = "") -> None:
        st = _load_store()
        st["decision_log"].insert(
            0,
            {
                "at": datetime.now().isoformat(),
                "by": uname,
                "kind": kind,
                "label": label,
                "decision": decision,
                "reason": reason,
            },
        )
        st["decision_log"] = st["decision_log"][:120]
        _save_store(st)

    def _item_key(kind: str, label: str) -> str:
        return f"{kind}|{label}".strip().lower()

    def _get_assigned_owner(item_key: str) -> str:
        st = _load_store()
        assigns = st.get("assignments", {})
        if isinstance(assigns, dict):
            return str(assigns.get(item_key, "unassigned") or "unassigned")
        return "unassigned"

    def _set_assigned_owner(item_key: str, owner: str) -> None:
        st = _load_store()
        assigns = st.get("assignments", {})
        if not isinstance(assigns, dict):
            assigns = {}
        assigns[item_key] = owner
        st["assignments"] = assigns
        _save_store(st)

    def _log_handover(stage: str, note: str) -> None:
        st = _load_store()
        st["handover_log"].insert(
            0,
            {
                "at": datetime.now().isoformat(),
                "by": uname,
                "stage": stage,
                "note": note.strip(),
            },
        )
        st["handover_log"] = st["handover_log"][:120]
        _save_store(st)

    def _clear_feedback():
        err_t.value = ""
        ok_t.value = ""

    def _btn_style(bg: str | None = None, fg: str | None = None) -> ft.ButtonStyle:
        return ft.ButtonStyle(bgcolor=bg, color=fg, shape=ft.RoundedRectangleBorder(radius=8))

    def _age_hours(dt: datetime | None) -> int:
        if not dt:
            return 0
        return max(0, int((datetime.now() - dt).total_seconds() // 3600))

    def _priority_badge(hours_open: int) -> tuple[str, str, str]:
        if hours_open >= 72:
            return ("P1 Critical", RED, "p1")
        if hours_open >= 24:
            return ("P2 High", AMBER, "p2")
        return ("P3 Normal", BLUE, "p3")

    def _render_overdue_invoices() -> tuple[int, int]:
        overdue_col.controls.clear()
        count = 0
        max_days = 0
        if not oid:
            overdue_col.controls.append(ft.Text("No workspace selected.", color=P("muted"), size=12))
            return count, max_days

        with get_session() as db:
            rows = db.query(InvoiceRow).filter_by(organization_id=oid).order_by(InvoiceRow.created_at.desc()).limit(120).all()

        today = date.today()
        flagged = []
        for r in rows:
            st = (r.status or "").strip().lower()
            if st in ("paid", "cancelled", "void"):
                continue
            if r.due_date and r.due_date < today:
                flagged.append(r)

        count = len(flagged)
        for r in flagged[:10]:
            days_over = (today - r.due_date).days if r.due_date else 0
            max_days = max(max_days, days_over)
            overdue_col.controls.append(ft.Text(f"{r.invoice_number}  |  {days_over}d overdue  |  {r.customer_name}", color=P("text"), size=11))
        if not overdue_col.controls:
            overdue_col.controls.append(ft.Text("No overdue invoices.", color=P("muted"), size=12))
        return count, max_days

    def _render_low_stock() -> int:
        low_stock_col.controls.clear()
        products = inv_svc.get_low_stock()
        for p in products[:10]:
            risk = "Severe" if p.stock <= 0 else "Watch"
            low_stock_col.controls.append(ft.Text(f"{p.name}  |  {risk}  |  on hand {p.stock}  |  min {p.min_stock}", color=P("text"), size=11))
        if not low_stock_col.controls:
            low_stock_col.controls.append(ft.Text("Stock levels are healthy.", color=P("muted"), size=12))
        return len(products)

    def _render_staffing_watch() -> tuple[int, int]:
        staffing_col.controls.clear()
        pending_leaves = hr_svc.get_leave_requests(status="pending")
        pending_claims = hr_svc.get_claims(status="draft")

        for lv in pending_leaves[:6]:
            hours_open = _age_hours(getattr(lv, "created_at", None))
            pri, _, _ = _priority_badge(hours_open)
            staffing_col.controls.append(ft.Text(f"Leave pending  |  Employee #{lv.employee_id}  |  open {hours_open}h  |  {pri}", color=P("text"), size=11))
        for c in pending_claims[:6]:
            hours_open = _age_hours(getattr(c, "created_at", None))
            pri, _, _ = _priority_badge(hours_open)
            staffing_col.controls.append(ft.Text(f"Claim pending  |  {c.title}  |  {currency_symbol}{float(c.amount or 0):,.2f}  |  {pri}", color=P("text"), size=11))
        if not staffing_col.controls:
            staffing_col.controls.append(ft.Text("No staffing escalations.", color=P("muted"), size=12))
        return len(pending_leaves), len(pending_claims)

    def _render_decision_log():
        decision_log_col.controls.clear()
        st = _load_store()
        rows = st.get("decision_log", [])
        for r in rows[:15]:
            dt = str(r.get("at") or "").replace("T", " ")[:16]
            decision_log_col.controls.append(
                ft.Text(
                    f"{dt}  |  {r.get('decision','').upper()}  |  {r.get('kind','')}  |  {r.get('label','')}  |  {r.get('by','')}",
                    color=P("text"),
                    size=11,
                )
            )
            if r.get("reason"):
                decision_log_col.controls.append(ft.Text(f"Reason: {r.get('reason')}", color=P("muted"), size=10))
        if not decision_log_col.controls:
            decision_log_col.controls.append(ft.Text("No decision logs yet.", color=P("muted"), size=12))

    def _render_handover_section():
        checklist_col.controls.clear()
        handover_log_col.controls.clear()
        checklist_boxes.clear()
        st = _load_store()
        saved = st.get("checklist", {})
        for label in checklist_labels:
            cb = ft.Checkbox(label=label, value=bool(saved.get(label, False)), fill_color=P("primary"), check_color=P("white"))
            checklist_boxes.append(cb)
            checklist_col.controls.append(cb)
        for r in st.get("handover_log", [])[:12]:
            dt = str(r.get("at") or "").replace("T", " ")[:16]
            handover_log_col.controls.append(
                ft.Text(f"{dt}  |  {r.get('stage','')}  |  {r.get('by','')}  |  {r.get('note','')}", color=P("text"), size=11)
            )
        if not handover_log_col.controls:
            handover_log_col.controls.append(ft.Text("No handover records yet.", color=P("muted"), size=12))

    def _save_checklist(_):
        _clear_feedback()
        st = _load_store()
        st["checklist"] = {cb.label: bool(cb.value) for cb in checklist_boxes}
        _save_store(st)
        ok_t.value = "Checklist saved."
        _render_handover_section()
        page.update()

    def _handover_outgoing(_):
        _clear_feedback()
        note = (handover_note.value or "").strip()
        if not note:
            err_t.value = "Add a handover note before outgoing sign-off."
            page.update()
            return
        _log_handover("Outgoing sign-off", note)
        ok_t.value = "Outgoing handover signed."
        handover_note.value = ""
        _render_handover_section()
        page.update()

    def _handover_incoming(_):
        _clear_feedback()
        note = (handover_note.value or "").strip() or "Incoming shift acknowledged."
        _log_handover("Incoming acknowledgment", note)
        ok_t.value = "Incoming handover acknowledged."
        handover_note.value = ""
        _render_handover_section()
        page.update()

    def _collect_queue() -> tuple[list[dict], int, int, int, int, int]:
        pending_discounts = sales_svc.get_discount_requests("pending")
        pending_transfers = inv_svc.list_pending_incoming_inventory_transfers()
        pending_claims = hr_svc.get_claims(status="draft")
        pending_leaves = hr_svc.get_leave_requests(status="pending")

        try:
            emp_by_id = {int(e.id): e.full_name for e in (hr_svc.get_employees(None) or []) if getattr(e, "id", None) is not None}
        except Exception:
            emp_by_id = {}
        try:
            leave_type_names = {int(lt.id): (lt.name or "Leave") for lt in (hr_svc.get_leave_types() or []) if getattr(lt, "id", None) is not None}
        except Exception:
            leave_type_names = {}

        def _approve_discount(req_id: int, label: str):
            def fn(_):
                _clear_feedback()
                if uid is None:
                    err_t.value = "You need to be signed in to approve."
                    page.update()
                    return
                try:
                    sales_svc.approve_discount_request(req_id, uid)
                    _log_decision("Discount Approval", label, "approved")
                    ok_t.value = f"Discount request #{req_id} approved."
                    refresh()
                    page.update()
                except Exception as ex:
                    err_t.value = str(ex)
                    page.update()
            return fn

        def _reject_discount(req_id: int, label: str):
            def fn(_):
                _clear_feedback()
                if uid is None:
                    err_t.value = "You need to be signed in to reject."
                    page.update()
                    return
                reason = (reject_reason_f.value or "").strip()
                if not reason:
                    err_t.value = "Rejection reason is required."
                    page.update()
                    return
                try:
                    sales_svc.reject_discount_request(req_id, uid, reason)
                    _log_decision("Discount Approval", label, "rejected", reason)
                    ok_t.value = f"Discount request #{req_id} rejected."
                    reject_reason_f.value = ""
                    refresh()
                    page.update()
                except Exception as ex:
                    err_t.value = str(ex)
                    page.update()
            return fn

        def _approve_transfer(tid: int, label: str):
            def fn(_):
                _clear_feedback()
                if uid is None:
                    err_t.value = "You need to be signed in to approve."
                    page.update()
                    return
                try:
                    inv_svc.approve_inventory_transfer(tid)
                    _log_decision("Inventory Transfer", label, "approved")
                    ok_t.value = f"Transfer #{tid} approved."
                    refresh()
                    page.update()
                except Exception as ex:
                    err_t.value = str(ex)
                    page.update()
            return fn

        def _reject_transfer(tid: int, label: str):
            def fn(_):
                _clear_feedback()
                if uid is None:
                    err_t.value = "You need to be signed in to reject."
                    page.update()
                    return
                reason = (reject_reason_f.value or "").strip()
                if not reason:
                    err_t.value = "Rejection reason is required."
                    page.update()
                    return
                try:
                    inv_svc.reject_inventory_transfer(tid)
                    _log_decision("Inventory Transfer", label, "rejected", reason)
                    ok_t.value = f"Transfer #{tid} rejected."
                    reject_reason_f.value = ""
                    refresh()
                    page.update()
                except Exception as ex:
                    err_t.value = str(ex)
                    page.update()
            return fn

        def _approve_claim(cid: int, label: str):
            def fn(_):
                _clear_feedback()
                if uid is None:
                    err_t.value = "You need to be signed in to approve."
                    page.update()
                    return
                try:
                    hr_svc.approve_claim(cid, uid)
                    _log_decision("Expense Claim", label, "approved")
                    ok_t.value = f"Claim #{cid} approved."
                    refresh()
                    page.update()
                except Exception as ex:
                    err_t.value = str(ex)
                    page.update()
            return fn

        def _reject_claim(cid: int, label: str):
            def fn(_):
                _clear_feedback()
                if uid is None:
                    err_t.value = "You need to be signed in to reject."
                    page.update()
                    return
                reason = (reject_reason_f.value or "").strip()
                if not reason:
                    err_t.value = "Rejection reason is required."
                    page.update()
                    return
                try:
                    hr_svc.reject_claim(cid)
                    _log_decision("Expense Claim", label, "rejected", reason)
                    ok_t.value = f"Claim #{cid} rejected."
                    reject_reason_f.value = ""
                    refresh()
                    page.update()
                except Exception as ex:
                    err_t.value = str(ex)
                    page.update()
            return fn

        def _approve_leave(lid: int, label: str):
            def fn(_):
                _clear_feedback()
                if uid is None:
                    err_t.value = "You need to be signed in to approve."
                    page.update()
                    return
                try:
                    hr_svc.approve_leave(lid, uid)
                    _log_decision("Leave Request", label, "approved")
                    ok_t.value = f"Leave request #{lid} approved."
                    refresh()
                    page.update()
                except Exception as ex:
                    err_t.value = str(ex)
                    page.update()
            return fn

        def _reject_leave(lid: int, label: str):
            def fn(_):
                _clear_feedback()
                if uid is None:
                    err_t.value = "You need to be signed in to reject."
                    page.update()
                    return
                reason = (reject_reason_f.value or "").strip()
                if not reason:
                    err_t.value = "Rejection reason is required."
                    page.update()
                    return
                try:
                    hr_svc.reject_leave(lid)
                    _log_decision("Leave Request", label, "rejected", reason)
                    ok_t.value = f"Leave request #{lid} rejected."
                    reject_reason_f.value = ""
                    refresh()
                    page.update()
                except Exception as ex:
                    err_t.value = str(ex)
                    page.update()
            return fn

        queue: list[dict] = []
        auto_escalated = 0

        def _auto_route_owner(kind: str, label: str, created_at: datetime | None, owner: str) -> str:
            nonlocal auto_escalated
            if not escalation_state["auto"]:
                return owner
            if owner not in ("", "unassigned", "none", "null"):
                return owner
            hrs = _age_hours(created_at)
            item_key = _item_key(kind, label)
            if hrs >= 72:
                _set_assigned_owner(item_key, uname)
                auto_escalated += 1
                return uname
            if hrs >= 24:
                _set_assigned_owner(item_key, "Deputy Manager")
                auto_escalated += 1
                return "Deputy Manager"
            return "unassigned"
        for d in pending_discounts:
            label = f"{d.product_name} x{d.quantity}"
            discount_pct = float(getattr(d, "discount_percentage", 0.0) or 0.0)
            regular_price = float(getattr(d, "regular_price", 0.0) or 0.0)
            requested_price = float(getattr(d, "requested_price", 0.0) or 0.0)
            quantity = float(getattr(d, "quantity", 0.0) or 0.0)
            impact = max(0.0, (regular_price - requested_price) * quantity)
            key = _item_key("Discount Approval", label)
            created_at = getattr(d, "created_at", None)
            owner = _auto_route_owner("Discount Approval", label, created_at, _get_assigned_owner(key))
            req_name = emp_by_id.get(int(d.requested_by or 0), f"User #{d.requested_by}")
            headline = f"Sales price exception — {d.product_name}"
            detail_lines = [
                f"Qty {d.quantity}: list {currency_symbol}{float(d.regular_price):,.2f} → requested {currency_symbol}{float(d.requested_price):,.2f} ({float(d.discount_percentage):.1f}% off).",
                f"Asked by {req_name}. If you approve, a sale is recorded at the discounted price (stock must cover the quantity).",
            ]
            queue.append(
                {
                    "item_key": key,
                    "owner": owner,
                    "kind": "Discount Approval",
                    "type_key": "discount",
                    "label": label,
                    "headline": headline,
                    "detail_lines": detail_lines,
                    "created_at": created_at,
                    "approve": _approve_discount(d.id, label),
                    "reject": _reject_discount(d.id, label),
                }
            )
        for t in pending_transfers:
            tid = int(t.get("id") or 0)
            label = f"From {t.get('from_name') or 'N/A'} | {t.get('summary') or 'N/A'}"
            key = _item_key("Inventory Transfer", label)
            created_at = t.get("created_at")
            owner = _auto_route_owner("Inventory Transfer", label, created_at, _get_assigned_owner(key))
            fn_from = t.get("from_name") or "Another workspace"
            note = (t.get("note") or "").strip()
            headline = f"Incoming stock transfer — from {fn_from}"
            detail_lines = [
                f"Lines: {t.get('summary') or '—'}",
                "Approve: receive stock into this workspace. Reject: decline so the sender keeps their stock.",
            ]
            if note:
                detail_lines.insert(1, f"Their note: {note}")
            queue.append(
                {
                    "item_key": key,
                    "owner": owner,
                    "kind": "Inventory Transfer",
                    "type_key": "transfer",
                    "label": label,
                    "headline": headline,
                    "detail_lines": detail_lines,
                    "created_at": created_at,
                    "approve": _approve_transfer(tid, label),
                    "reject": _reject_transfer(tid, label),
                }
            )
        for c in pending_claims:
            label = f"{c.title} | {currency_symbol}{float(c.amount or 0):,.2f}"
            claim_amount = float(c.amount or 0.0)
            key = _item_key("Expense Claim", label)
            created_at = getattr(c, "created_at", None)
            owner = _auto_route_owner("Expense Claim", label, created_at, _get_assigned_owner(key))
            en = emp_by_id.get(int(c.employee_id or 0), f"Employee #{c.employee_id}")
            headline = f"Expense claim — {c.title}"
            detail_lines = [
                f"{currency_symbol}{float(c.amount or 0):,.2f} · category {c.category} · date {c.date} · by {en}",
            ]
            rn = (c.receipt_note or "").strip()
            if rn:
                detail_lines.append(f"Receipt / note: {rn[:160]}{'…' if len(rn) > 160 else ''}")
            detail_lines.append("Approve: marks the claim approved for finance / payroll follow-up.")
            queue.append(
                {
                    "item_key": key,
                    "owner": owner,
                    "kind": "Expense Claim",
                    "type_key": "claim",
                    "label": label,
                    "headline": headline,
                    "detail_lines": detail_lines,
                    "created_at": created_at,
                    "approve": _approve_claim(c.id, label),
                    "reject": _reject_claim(c.id, label),
                }
            )
        for lv in pending_leaves:
            label = f"Employee #{lv.employee_id} | {lv.start_date} to {lv.end_date}"
            leave_days = float(lv.days or 0.0)
            key = _item_key("Leave Request", label)
            created_at = getattr(lv, "created_at", None)
            owner = _auto_route_owner("Leave Request", label, created_at, _get_assigned_owner(key))
            lt_name = leave_type_names.get(int(lv.leave_type_id or 0), f"Leave type #{lv.leave_type_id}")
            en = emp_by_id.get(int(lv.employee_id or 0), f"Employee #{lv.employee_id}")
            headline = f"Leave request — {lt_name}"
            detail_lines = [
                f"{en}: {lv.start_date} → {lv.end_date} ({float(lv.days or 0)} day(s)).",
            ]
            rs = (lv.reason or "").strip()
            if rs:
                detail_lines.append(f"Reason: {rs[:200]}{'…' if len(rs) > 200 else ''}")
            detail_lines.append("Approve or reject the time away request for this employee.")
            queue.append(
                {
                    "item_key": key,
                    "owner": owner,
                    "kind": "Leave Request",
                    "type_key": "leave",
                    "label": label,
                    "headline": headline,
                    "detail_lines": detail_lines,
                    "created_at": created_at,
                    "approve": _approve_leave(lv.id, label),
                    "reject": _reject_leave(lv.id, label),
                }
            )

        queue.sort(key=lambda x: x.get("created_at") or datetime.min, reverse=False)
        return queue, len(pending_discounts), len(pending_transfers), len(pending_claims), len(pending_leaves), auto_escalated

    def _render_queue(queue: list[dict], queue_total: int) -> tuple[int, int, int]:
        approvals_col.controls.clear()
        breach_24 = 0
        breach_72 = 0
        shown = 0
        kind_filter = queue_state["kind"]
        active_filter = queue_state["priority"]
        owner_filter = queue_state["owner"]
        for item in queue:
            tk = str(item.get("type_key") or "")
            if kind_filter != "all" and tk != kind_filter:
                continue
            created_at = item.get("created_at")
            hours_open = _age_hours(created_at)
            pri, pri_color, pri_key = _priority_badge(hours_open)
            if active_filter != "all" and pri_key != active_filter:
                continue
            owner = str(item.get("owner") or "unassigned")
            if owner_filter == "mine" and owner != uname:
                continue
            if owner_filter == "unassigned" and owner != "unassigned":
                continue
            if hours_open >= 24:
                breach_24 += 1
            if hours_open >= 72:
                breach_72 += 1
            shown += 1
            stamp = format_datetime_for_auth(created_at, auth, "%Y-%m-%d %H:%M", "N/A")
            item_key = str(item.get("item_key") or "")
            chip_txt, chip_bg = _TYPE_CHIP.get(tk, ("Item", P("muted")))
            headline = str(item.get("headline") or f"{item.get('kind', '')} — {item.get('label', '')}")
            detail_lines = item.get("detail_lines")
            if not isinstance(detail_lines, list):
                detail_lines = [str(item.get("label") or "")]

            def _assign(owner_value: str, key=item_key):
                _set_assigned_owner(key, owner_value)
                ok_t.value = f"Assigned to {owner_value}."
                refresh()
                page.update()

            actions = ft.Column(
                [
                    ft.Text("Actions", size=10, color=P("muted"), weight=ft.FontWeight.W_600),
                    ft.FilledButton(
                        "Approve",
                        width=200,
                        on_click=item["approve"],
                        style=ft.ButtonStyle(bgcolor=GREEN, color=P("white"), shape=ft.RoundedRectangleBorder(radius=8)),
                    ),
                    ft.OutlinedButton(
                        "Reject",
                        width=200,
                        on_click=item["reject"],
                        style=ft.ButtonStyle(
                            bgcolor=P("surface"),
                            color=P("text"),
                            side=ft.BorderSide(1, P("border")),
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                    ),
                    ft.Row(
                        [
                            popup_menu_button(
                                icon=ft.Icons.PERSON_ADD_ALT_1_OUTLINED,
                                tooltip="Assign owner",
                                items=[
                                    popup_menu_item(f"Assign to {uname}", on_click=lambda e, u=uname: _assign(u)),
                                    popup_menu_item("Assign to Deputy Manager", on_click=lambda e: _assign("Deputy Manager")),
                                    popup_menu_item("Set Unassigned", on_click=lambda e: _assign("unassigned")),
                                ],
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                ],
                spacing=8,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                width=216,
            )
            approvals_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Row(
                                        [
                                            status_badge(chip_txt, color=chip_bg),
                                            status_badge(pri, color=pri_color),
                                            ft.Text(headline, color=P("text"), size=13, weight=ft.FontWeight.W_600, expand=True),
                                        ],
                                        spacing=8,
                                        vertical_alignment=ft.CrossAxisAlignment.START,
                                    ),
                                    *[ft.Text(line, color=P("text"), size=11) for line in detail_lines if line],
                                    ft.Text(f"Created {stamp} · open {hours_open}h · routing: {owner}", color=P("muted"), size=10),
                                ],
                                spacing=8,
                                expand=True,
                            ),
                            actions,
                        ],
                        spacing=14,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=16,
                    padding=ft.Padding.all(14),
                )
            )
            if shown >= 18:
                break
        if not approvals_col.controls:
            if queue_total == 0:
                empty_msg = "Nothing is waiting for approval."
            else:
                empty_msg = (
                    f"{queue_total} task(s) exist, but none match your filters. "
                    "Set each filter to the first option (“All…”) or tap Clear filters."
                )
            approvals_col.controls.append(
                panel(
                    ft.Column(
                        [
                            ft.Text(empty_msg, color=P("muted"), size=13),
                            ft.FilledButton(
                                "Clear filters",
                                icon=ft.Icons.FILTER_ALT_OFF_OUTLINED,
                                on_click=lambda e: _reset_queue_filters(e),
                                style=ft.ButtonStyle(bgcolor=PRIMARY, color=P("white")),
                            ),
                        ],
                        spacing=14,
                        tight=True,
                    ),
                    padding=20,
                )
            )
        return shown, breach_24, breach_72

    def _set_priority(key: str):
        v = (key or "all").strip().lower() or "all"
        queue_state["priority"] = v if v in ("all", "p1", "p2", "p3") else "all"
        refresh()
        page.update()

    def _set_owner_filter(key: str):
        v = (key or "all").strip().lower() or "all"
        queue_state["owner"] = v if v in ("all", "unassigned", "mine") else "all"
        refresh()
        page.update()

    def _reset_queue_filters(_e=None):
        queue_state["kind"] = "all"
        queue_state["priority"] = "all"
        queue_state["owner"] = "all"
        refresh()
        page.update()

    def _set_kind(key: str):
        v = (key or "all").strip().lower() or "all"
        queue_state["kind"] = v if v in ("all", "discount", "transfer", "claim", "leave") else "all"
        refresh()
        page.update()

    def _set_auto_escalation(value: bool):
        escalation_state["auto"] = bool(value)
        refresh()
        page.update()

    def _render_queue_filters():
        queue_filter_host.controls.clear()
        k = queue_state["kind"]
        pr = queue_state["priority"]
        ow = queue_state["owner"]

        dd_kind = themed_dropdown(
            label="Work type",
            width=220,
            value=k if k in ("all", "discount", "transfer", "claim", "leave") else "all",
            options=[
                ft.DropdownOption(key="all", text="All types"),
                ft.DropdownOption(key="discount", text="Sales discounts"),
                ft.DropdownOption(key="transfer", text="Incoming stock"),
                ft.DropdownOption(key="claim", text="Expense claims"),
                ft.DropdownOption(key="leave", text="Leave requests"),
            ],
            on_select=lambda e: _set_kind(str(getattr(e.control, "value", None) or "all")),
        )
        dd_pri = themed_dropdown(
            label="Urgency (age)",
            width=200,
            value=pr if pr in ("all", "p1", "p2", "p3") else "all",
            options=[
                ft.DropdownOption(key="all", text="All urgency levels"),
                ft.DropdownOption(key="p1", text="P1 — 72h+ open"),
                ft.DropdownOption(key="p2", text="P2 — 24h+ open"),
                ft.DropdownOption(key="p3", text="P3 — under 24h"),
            ],
            on_select=lambda e: _set_priority(str(getattr(e.control, "value", None) or "all")),
        )
        dd_own = themed_dropdown(
            label="Assigned",
            width=200,
            value=ow if ow in ("all", "unassigned", "mine") else "all",
            options=[
                ft.DropdownOption(key="all", text="Everyone"),
                ft.DropdownOption(key="unassigned", text="Unassigned only"),
                ft.DropdownOption(key="mine", text="Assigned to me"),
            ],
            on_select=lambda e: _set_owner_filter(str(getattr(e.control, "value", None) or "all")),
        )
        clear_btn = ft.OutlinedButton(
            "Clear filters",
            icon=ft.Icons.FILTER_ALT_OFF_OUTLINED,
            on_click=lambda e: _reset_queue_filters(e),
            style=ft.ButtonStyle(color=PRIMARY, side=ft.BorderSide(1, PRIMARY)),
        )
        queue_filter_host.controls.append(
            panel(
                ft.Column(
                    [
                        ft.Text("Filters", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                        ft.Text(
                            "Same idea as Staff Accounts: pick from the lists, then scroll tasks below.",
                            color=P("muted"),
                            size=11,
                        ),
                        ft.Row(
                            [dd_kind, dd_pri, dd_own],
                            spacing=10,
                            wrap=False,
                            scroll=ft.ScrollMode.AUTO,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                            alignment=ft.MainAxisAlignment.START,
                        ),
                        ft.Row([clear_btn], spacing=8),
                    ],
                    spacing=10,
                    tight=True,
                ),
                padding=16,
            )
        )

    def _render_alerts():
        parts: list[ft.Control] = []
        if not oid:
            parts.append(
                ft.Container(
                    content=ft.Text("Choose a workspace so pending approvals and risk lists load.", color=AMBER, size=12),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, AMBER),
                    border_radius=8,
                )
            )
        elif uid is None:
            parts.append(
                ft.Container(
                    content=ft.Text("Sign in again to record approvals under your user.", color=RED, size=12),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, RED),
                    border_radius=8,
                )
            )
        if oid and not inv_svc.can_approve_inter_workspace_inventory_transfers():
            parts.append(
                ft.Text(
                    "Incoming stock transfers from other workspaces only appear for managers or admins in this workspace.",
                    color=P("muted"),
                    size=11,
                )
            )
        # Avoid content=None on web; Flet 0.84 has no ft.SizedBox — use empty tight Column.
        alerts_host.content = ft.Column(parts, spacing=8) if parts else ft.Column([], spacing=0, tight=True)

    def _kpi_tile(label: str, value: str, note: str, accent: str, icon: str) -> ft.Container:
        return ft.Container(
            expand=True,
            content=card(
                ft.Column(
                    [
                        ft.Row([ft.Icon(icon, color=accent, size=16), ft.Text(label, color=P("muted"), size=11)], spacing=6),
                        ft.Text(value, color=P("text"), size=22, weight=ft.FontWeight.W_600),
                        ft.Text(note, color=P("muted"), size=10),
                    ],
                    spacing=3,
                    tight=True,
                ),
                padding=12,
            ),
        )

    def _build_kpi_row() -> ft.Control:
        q = int(metrics_cache["queue_total"])
        s24 = int(metrics_cache["sla24"])
        s72 = int(metrics_cache["sla72"])
        low = int(metrics_cache["low_stock"])
        ovd = int(metrics_cache["overdue"])
        lev = int(metrics_cache["leave_pending"])
        clm = int(metrics_cache["claim_pending"])
        sla_total = s24 + s72
        commercial_risk = ovd + low
        people_back = lev + clm
        sla_accent = RED if s72 else (AMBER if s24 else GREEN)
        comm_accent = RED if ovd >= 5 else (AMBER if commercial_risk > 0 else GREEN)
        people_accent = AMBER if people_back >= 1 else GREEN
        # Do not use expand=True here: inside app ListView it steals all remaining height → gray slab.
        return ft.Row(
            [
                _kpi_tile("Inbox", str(q), "Awaiting approval", BLUE, ft.Icons.INBOX_OUTLINED),
                _kpi_tile("SLA", str(sla_total), f"{s24} at 24h · {s72} at 72h", sla_accent, ft.Icons.SCHEDULE_OUTLINED),
                _kpi_tile("Revenue & stock", str(commercial_risk), f"{ovd} overdue · {low} low stock", comm_accent, ft.Icons.RECEIPT_LONG_OUTLINED),
                _kpi_tile("HR", str(people_back), f"{lev} leave · {clm} claims", people_accent, ft.Icons.GROUP_OUTLINED),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
            alignment=ft.MainAxisAlignment.START,
            wrap=False,
            scroll=ft.ScrollMode.AUTO,
        )

    def refresh():
        queue, *_ = _collect_queue()
        q_total = len(queue)
        shown_ct, sla24, sla72 = _render_queue(queue, q_total)
        if q_total == 0:
            queue_meta.value = "Queue is empty."
        elif shown_ct >= 18:
            queue_meta.value = f"Showing first 18 of {q_total} task(s). Narrow filters to locate the rest."
        elif shown_ct < q_total:
            queue_meta.value = f"Showing {shown_ct} of {q_total} task(s) (filters are hiding some)."
        else:
            queue_meta.value = f"Showing {shown_ct} of {q_total} task(s)."
        low_cnt = _render_low_stock()
        overdue_cnt, _ = _render_overdue_invoices()
        leave_cnt, claim_cnt = _render_staffing_watch()
        _render_queue_filters()
        _render_decision_log()
        _render_handover_section()

        metrics_cache["queue_total"] = q_total
        metrics_cache["sla24"] = sla24
        metrics_cache["sla72"] = sla72
        metrics_cache["low_stock"] = low_cnt
        metrics_cache["overdue"] = overdue_cnt
        metrics_cache["leave_pending"] = leave_cnt
        metrics_cache["claim_pending"] = claim_cnt
        kpi_row_host.content = _build_kpi_row()
        _render_alerts()

    refresh()

    allowed_mods = set(getattr(user, "allowed_modules", []) or [])
    reports_view = build_settings(
        auth,
        user_svc=user_svc,
        logo_svc=logo_svc,
        routing_svc=routing_svc,
        limit_svc=limit_svc,
        page=page,
        accounts_svc=accounts_svc,
        initial_tab="reports",
        report_only=True,
        show_header=False,
    )

    def _manager_quick_links() -> list[ft.Control]:
        if not on_navigate:
            return []
        qrow: list[ft.Control] = []
        if "crm" in allowed_mods:
            qrow.append(
                ft.OutlinedButton(
                    "CRM — Pipeline",
                    icon=ft.Icons.TRENDING_UP_OUTLINED,
                    on_click=lambda _: on_navigate("crm", "pipeline"),
                )
            )
            qrow.append(
                ft.OutlinedButton(
                    "CRM — Overview",
                    icon=ft.Icons.DASHBOARD_OUTLINED,
                    on_click=lambda _: on_navigate("crm", "overview"),
                )
            )
        if "accounts" in allowed_mods:
            qrow.append(
                ft.OutlinedButton(
                    "Accounts — Reports",
                    icon=ft.Icons.ASSESSMENT_OUTLINED,
                    on_click=lambda _: on_navigate("accounts", "reports"),
                )
            )
        if not qrow:
            return []
        return [
            ft.Container(
                content=ft.Row(
                    qrow,
                    spacing=8,
                    wrap=False,
                    scroll=ft.ScrollMode.AUTO,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ),
            divider(),
        ]

    _hub_body = ft.Column(
        [
            page_header(
                "Manager Operations Center",
                "Approve work items, watch risk, complete handover.",
            ),
            divider(),
            *_manager_quick_links(),
            section_title("Business Reports", "Generate and export workspace business reports."),
            reports_view,
            divider(),
            section_title(
                "Pending approvals",
                "Reject needs a reason in the box below. Approve / Reject buttons are on the right of each row.",
            ),
            alerts_host,
            ft.Container(
                content=ft.Row(
                    [
                        ft.Checkbox(
                            label="Auto-escalate by SLA (24h → Deputy, 72h → Manager)",
                            value=escalation_state["auto"],
                            on_change=lambda e: _set_auto_escalation(bool(e.control.value)),
                            fill_color=P("primary"),
                            check_color=P("white"),
                        ),
                    ],
                    spacing=8,
                ),
                padding=ft.Padding.symmetric(horizontal=4, vertical=4),
            ),
            queue_filter_host,
            reject_reason_f,
            ft.Container(content=queue_meta, padding=ft.Padding.only(left=2, bottom=4)),
            approvals_col,
            ft.Row(
                [
                    ft.OutlinedButton("Refresh", on_click=lambda e: (refresh(), page.update())),
                    ft.Container(content=err_t, expand=True),
                    ft.Container(content=ok_t, expand=True),
                ],
                spacing=12,
                wrap=False,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            divider(),
            panel(
                ft.Text(
                    f"{timezone_label(auth)} {format_now(auth, '%Y-%m-%d %H:%M')}",
                    color=P("muted"),
                    size=11,
                ),
                padding=12,
            ),
            kpi_row_host,
            divider(),
            section_title("Operational risk", "Inventory, receivables, and HR watch lists."),
            ft.Column(
                [
                    panel(
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Icon(ft.Icons.INVENTORY_2_OUTLINED, size=16, color=AMBER),
                                        ft.Text("Inventory risk", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                                    ],
                                    spacing=8,
                                ),
                                ft.Text("Low or zero stock", color=P("muted"), size=11),
                                low_stock_col,
                            ],
                            spacing=8,
                            tight=True,
                        ),
                        padding=12,
                    ),
                    panel(
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Icon(ft.Icons.RECEIPT_LONG_OUTLINED, size=16, color=RED),
                                        ft.Text("Receivables risk", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                                    ],
                                    spacing=8,
                                ),
                                ft.Text("Overdue invoices", color=P("muted"), size=11),
                                overdue_col,
                            ],
                            spacing=8,
                            tight=True,
                        ),
                        padding=12,
                    ),
                    panel(
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Icon(ft.Icons.GROUP_OUTLINED, size=16, color=BLUE),
                                        ft.Text("Workforce watch", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                                    ],
                                    spacing=8,
                                ),
                                ft.Text("Pending leave & claims", color=P("muted"), size=11),
                                staffing_col,
                            ],
                            spacing=8,
                            tight=True,
                        ),
                        padding=10,
                    ),
                ],
                spacing=10,
                tight=True,
            ),
            divider(),
            section_title("Shift handover", "Checklist, sign-off, and notes for the next shift."),
            checklist_col,
            ft.Row(
                [
                    ft.Button("Save Checklist", on_click=_save_checklist, style=_btn_style(BLUE, P("white"))),
                    ft.Button("Sign-off Outgoing", on_click=_handover_outgoing, style=_btn_style(AMBER, P("white"))),
                    ft.Button("Acknowledge Incoming", on_click=_handover_incoming, style=_btn_style(GREEN, P("white"))),
                ],
                spacing=8,
                wrap=False,
                scroll=ft.ScrollMode.AUTO,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.START,
            ),
            handover_note,
            handover_log_col,
            divider(),
            section_title("Decision audit log", "Recent approve / reject actions."),
            decision_log_col,
        ],
        spacing=10,
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.START,
    )
    return ft.Container(
        alignment=ft.Alignment.TOP_LEFT,
        content=_hub_body,
    )
