from __future__ import annotations

import json
import os
from io import BytesIO
from datetime import date, datetime, timedelta

import flet as ft

from services.services import AuthService
from services.reporting import (
    ReportingService,
    analytics_rows_to_csv_bytes,
    analytics_run_to_json_bytes,
    build_export_file_name,
    build_report_metadata,
    canonical_report_row,
)
from ui.theme import P, PRIMARY, GREEN, RED, BLUE, field, divider, section_title, themed_dropdown, table_header, btn_primary, panel, status_badge, tab_btn
from ui.flet_files import save_file_to_user
from ui.timezone_utils import format_now, timezone_label


STAGES = ["new", "qualified", "proposal", "negotiation", "won", "lost"]
STAGE_LABELS = {
    "new": "New",
    "qualified": "Qualified",
    "proposal": "Proposal",
    "negotiation": "Negotiation",
    "won": "Won",
    "lost": "Lost",
}


def build_crm(
    auth: AuthService,
    page: ft.Page,
    currency: str = "$",
    *,
    initial_tab: str | None = None,
) -> ft.Control:
    user = auth.current_user
    oid = auth.organization_id or 0
    uname = getattr(user, "full_name", "User")
    reporting_svc = ReportingService(auth)

    err_t = ft.Text("", color=RED, size=12)
    ok_t = ft.Text("", color=GREEN, size=12)
    report_err_t = ft.Text("", color=RED, size=12)
    report_ok_t = ft.Text("", color=GREEN, size=12)
    view_err_t = ft.Text("", color=RED, size=12)
    view_ok_t = ft.Text("", color=GREEN, size=12)

    def _crm_dd(**kwargs):
        defaults = dict(
            color=P("text"),
            bgcolor=P("accent"),
            border_color=P("border"),
            focused_border_color=PRIMARY,
            border_radius=10,
        )
        defaults.update(kwargs)
        return themed_dropdown(**defaults)

    contacts_col = ft.Column(spacing=6, tight=True, expand=False)
    pipeline_col = ft.Column(spacing=10, tight=True, expand=False)
    activity_col = ft.Column(spacing=6, tight=True, expand=False)
    # Host containers must not expand inside scroll/layout or web paints a tall empty slab (surface/bg).
    kpi_host = ft.Container(expand=False)
    process_host = ft.Container(
        expand=False,
        alignment=ft.Alignment.TOP_LEFT,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        content=ft.Row(
            [],
            spacing=6,
            wrap=False,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.START,
            alignment=ft.MainAxisAlignment.START,
        ),
    )
    worklist_host = ft.Container(expand=False)

    active_tab = ["overview"]
    tabs_row = ft.Row(
        spacing=0,
        wrap=False,
        scroll=ft.ScrollMode.AUTO,
        vertical_alignment=ft.CrossAxisAlignment.START,
        alignment=ft.MainAxisAlignment.START,
    )
    body = ft.Column(spacing=14, tight=True, expand=False)
    partner_count_t = ft.Text("", color=P("muted"), size=12)

    c_name = field("Contact name", "e.g. Amina Hassan", expand=False, width=260)
    c_company = field("Company", "e.g. Acme Trading", expand=False, width=240)
    c_email = field("Email", "e.g. amina@acme.com", keyboard=ft.KeyboardType.EMAIL, expand=False, width=260)
    c_phone = field("Phone", "e.g. +255...", expand=False, width=200)

    o_title = field("Opportunity name", "e.g. Q3 supply contract", expand=False, width=280)
    o_value = field("Estimated value", "0.00", keyboard=ft.KeyboardType.NUMBER, expand=False, width=170)
    o_close = field("Expected close date", str(date.today()), expand=False, width=170)
    o_stage = _crm_dd(
        label="Stage",
        value="new",
        options=[ft.DropdownOption(key=s, text=STAGE_LABELS[s]) for s in STAGES],
        width=180,
        expand=False,
        dense=True,
    )
    o_contact = _crm_dd(label="Related contact", options=[], width=260, expand=False, dense=True)

    a_type = _crm_dd(
        label="Activity type",
        value="call",
        options=[
            ft.DropdownOption(key="call", text="Call"),
            ft.DropdownOption(key="email", text="Email"),
            ft.DropdownOption(key="meeting", text="Meeting"),
            ft.DropdownOption(key="todo", text="To-Do"),
        ],
        width=170,
        expand=False,
        dense=True,
    )
    a_due = field("Due date", str(date.today()), expand=False, width=170)
    a_summary = field("Summary / next action", "e.g. Follow up on revised pricing", expand=False, width=360)
    a_opp = _crm_dd(label="Opportunity", options=[], width=280, expand=False, dense=True)
    r_category = _crm_dd(
        label="Report category",
        value="overview",
        options=[
            ft.DropdownOption(key="overview", text="Overview"),
            ft.DropdownOption(key="contacts", text="Contacts"),
            ft.DropdownOption(key="opportunities", text="Opportunities"),
            ft.DropdownOption(key="activities", text="Activities"),
            ft.DropdownOption(key="pipeline", text="Pipeline Summary"),
        ],
        width=220,
        expand=False,
        dense=True,
    )
    r_range = _crm_dd(
        label="Date range",
        value="30d",
        options=[
            ft.DropdownOption(key="today", text="Today"),
            ft.DropdownOption(key="7d", text="Last 7 days"),
            ft.DropdownOption(key="30d", text="Last 30 days"),
            ft.DropdownOption(key="all", text="All time"),
        ],
        width=180,
        expand=False,
        dense=True,
    )
    r_format = _crm_dd(
        label="Format",
        value="excel",
        options=[
            ft.DropdownOption(key="word", text="Word (.docx)"),
            ft.DropdownOption(key="excel", text="Excel (.xlsx)"),
            ft.DropdownOption(key="powerpoint", text="PowerPoint (.pptx)"),
            ft.DropdownOption(key="csv", text="CSV (.csv)"),
            ft.DropdownOption(key="json", text="JSON (.json)"),
        ],
        width=200,
        expand=False,
        dense=True,
    )
    p_name = field("Preset name", "e.g. Weekly Pipeline", expand=False, width=220)
    p_pick = _crm_dd(label="Saved presets", options=[], width=260, expand=False, dense=True)
    v_name = field("View variant name", "e.g. My Open Deals", expand=False, width=220)
    v_pick = _crm_dd(label="Saved views", options=[], width=260, expand=False, dense=True)
    vf_stage = _crm_dd(
        label="Stage filter",
        value="all",
        options=[ft.DropdownOption(key="all", text="All stages")] + [
            ft.DropdownOption(key=s, text=STAGE_LABELS[s]) for s in STAGES
        ],
        width=180,
        expand=False,
        dense=True,
    )
    vf_activity = _crm_dd(
        label="Activity filter",
        value="all",
        options=[
            ft.DropdownOption(key="all", text="All"),
            ft.DropdownOption(key="open", text="Open"),
            ft.DropdownOption(key="done", text="Done"),
            ft.DropdownOption(key="overdue", text="Overdue"),
            ft.DropdownOption(key="due_today", text="Due today"),
            ft.DropdownOption(key="this_week", text="This week"),
        ],
        width=170,
        expand=False,
        dense=True,
    )

    def _empty_state(title: str, detail: str, icon: str = ft.Icons.INBOX_OUTLINED) -> ft.Control:
        return ft.Container(
            content=ft.Row(
                [
                    ft.Icon(icon, color=P("muted"), size=18),
                    ft.Column(
                        [
                            ft.Text(title, color=P("text"), size=12, weight=ft.FontWeight.W_600),
                            ft.Text(detail, color=P("muted"), size=11),
                        ],
                        spacing=2,
                        tight=True,
                    ),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=10,
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
        )

    def _store_path() -> str:
        os.makedirs("uploads", exist_ok=True)
        return os.path.join("uploads", f"crm_org_{oid}.json")

    def _load() -> dict:
        p = _store_path()
        if not os.path.exists(p):
            return {"contacts": [], "opportunities": [], "activities": [], "report_presets": [], "view_variants": []}
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            if not isinstance(data, dict):
                data = {}
            data.setdefault("contacts", [])
            data.setdefault("opportunities", [])
            data.setdefault("activities", [])
            data.setdefault("report_presets", [])
            data.setdefault("view_variants", [])
            return data
        except Exception:
            return {"contacts": [], "opportunities": [], "activities": [], "report_presets": [], "view_variants": []}

    def _save(data: dict) -> None:
        with open(_store_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _next_id(items: list[dict]) -> int:
        return max([int(x.get("id", 0) or 0) for x in items] + [0]) + 1

    def _clear_feedback():
        err_t.value = ""
        ok_t.value = ""

    def _stage_color(stage: str) -> str:
        s = (stage or "").strip().lower()
        if s == "won":
            return GREEN
        if s == "lost":
            return RED
        if s in ("proposal", "negotiation"):
            return BLUE
        return PRIMARY

    def _refresh_dropdowns(store: dict):
        contacts = store.get("contacts", [])
        opps = store.get("opportunities", [])
        presets = store.get("report_presets", [])
        o_contact.options = [
            ft.DropdownOption(key=str(c.get("id")), text=f"{c.get('name','')} · {c.get('company','')}")
            for c in contacts
        ]
        a_opp.options = [
            ft.DropdownOption(key=str(o.get("id")), text=f"{o.get('title','')} ({STAGE_LABELS.get(o.get('stage','new'),'New')})")
            for o in opps
        ]
        if not o_contact.value and o_contact.options:
            o_contact.value = o_contact.options[0].key
        if not a_opp.value and a_opp.options:
            a_opp.value = a_opp.options[0].key
        if not presets:
            p_pick.options = [ft.DropdownOption(key="", text="No saved presets yet")]
            p_pick.value = ""
        else:
            p_pick.options = [
                ft.DropdownOption(key=str(p.get("id")), text=str(p.get("name", f"Preset #{p.get('id')}")))
                for p in presets
            ]
            if not p_pick.value:
                p_pick.value = p_pick.options[0].key

    def _render():
        store = _load()
        contacts = store.get("contacts", [])
        opps = store.get("opportunities", [])
        acts = store.get("activities", [])
        _refresh_dropdowns(store)
        partner_count_t.value = f"{len(contacts)} active partner{'s' if len(contacts) != 1 else ''}"

        open_value = sum(float(o.get("value", 0) or 0) for o in opps if o.get("stage") not in ("won", "lost"))
        won_value = sum(float(o.get("value", 0) or 0) for o in opps if o.get("stage") == "won")
        due_today = 0
        for a in acts:
            if str(a.get("status", "open")).lower() != "open":
                continue
            try:
                if date.fromisoformat(str(a.get("due_date") or "")) <= date.today():
                    due_today += 1
            except Exception:
                continue

        kpi_host.content = ft.Row(
            [
                _kpi("Contacts", str(len(contacts)), BLUE),
                _kpi("Pipeline", f"{currency}{open_value:,.2f}", PRIMARY),
                _kpi("Won", f"{currency}{won_value:,.2f}", GREEN),
                _kpi("Activities due", str(due_today), RED if due_today else GREEN),
            ],
            spacing=10,
            wrap=False,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.START,
            alignment=ft.MainAxisAlignment.START,
        )
        stage_counts = {s: 0 for s in STAGES}
        for o in opps:
            s = str(o.get("stage", "new")).strip().lower()
            if s in stage_counts:
                stage_counts[s] += 1
        process_host.content = ft.Row(
            [
                ft.Text("Sales Process", color=P("muted"), size=11),
                ft.Container(width=8),
                *[
                    status_badge(
                        f"{STAGE_LABELS[s]} ({stage_counts[s]})",
                        color=_stage_color(s),
                    )
                    for s in STAGES
                ],
            ],
            spacing=6,
            wrap=False,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.START,
            alignment=ft.MainAxisAlignment.START,
        )

        def _is_overdue(a: dict) -> bool:
            if str(a.get("status", "open")).lower() != "open":
                return False
            try:
                return date.fromisoformat(str(a.get("due_date") or "")) < date.today()
            except Exception:
                return False

        def _is_due_today(a: dict) -> bool:
            if str(a.get("status", "open")).lower() != "open":
                return False
            try:
                return date.fromisoformat(str(a.get("due_date") or "")) == date.today()
            except Exception:
                return False

        def _is_this_week(a: dict) -> bool:
            if str(a.get("status", "open")).lower() != "open":
                return False
            try:
                d = date.fromisoformat(str(a.get("due_date") or ""))
                today_d = date.today()
                week_end = today_d.fromordinal(today_d.toordinal() + (6 - today_d.weekday()))
                return today_d <= d <= week_end
            except Exception:
                return False

        counts = {
            "open": sum(1 for a in acts if str(a.get("status", "open")).lower() == "open"),
            "overdue": sum(1 for a in acts if _is_overdue(a)),
            "due_today": sum(1 for a in acts if _is_due_today(a)),
            "this_week": sum(1 for a in acts if _is_this_week(a)),
        }

        active_activity_filter = (vf_activity.value or "all").strip().lower()
        worklist_host.content = ft.Row(
            [
                ft.Text("My Worklist", color=P("muted"), size=11),
                ft.OutlinedButton(
                    f"Open ({counts['open']})",
                    on_click=lambda e: _set_activity_filter("open"),
                    style=ft.ButtonStyle(
                        bgcolor=P("primary") if active_activity_filter == "open" else P("surface"),
                        color=P("white") if active_activity_filter == "open" else P("text"),
                    ),
                ),
                ft.OutlinedButton(
                    f"Overdue ({counts['overdue']})",
                    on_click=lambda e: _set_activity_filter("overdue"),
                    style=ft.ButtonStyle(
                        bgcolor=P("primary") if active_activity_filter == "overdue" else P("surface"),
                        color=P("white") if active_activity_filter == "overdue" else P("text"),
                    ),
                ),
                ft.OutlinedButton(
                    f"Due Today ({counts['due_today']})",
                    on_click=lambda e: _set_activity_filter("due_today"),
                    style=ft.ButtonStyle(
                        bgcolor=P("primary") if active_activity_filter == "due_today" else P("surface"),
                        color=P("white") if active_activity_filter == "due_today" else P("text"),
                    ),
                ),
                ft.OutlinedButton(
                    f"This Week ({counts['this_week']})",
                    on_click=lambda e: _set_activity_filter("this_week"),
                    style=ft.ButtonStyle(
                        bgcolor=P("primary") if active_activity_filter == "this_week" else P("surface"),
                        color=P("white") if active_activity_filter == "this_week" else P("text"),
                    ),
                ),
                ft.OutlinedButton("Clear", on_click=lambda e: _set_activity_filter("all")),
            ],
            spacing=8,
            wrap=False,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.START,
            alignment=ft.MainAxisAlignment.START,
        )

        contacts_col.controls.clear()
        for c in contacts:
            contacts_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(c.get("name", "—"), color=P("text"), size=12, weight=ft.FontWeight.W_600),
                                    ft.Text(f"{c.get('company','')} · {c.get('email','')} · {c.get('phone','')}", color=P("muted"), size=11),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                )
            )
        if not contacts_col.controls:
            contacts_col.controls.append(
                _empty_state(
                    "No contacts yet",
                    "Open the Partners tab and use Add business partner.",
                    ft.Icons.PERSON_ADD_ALT_1_OUTLINED,
                )
            )

        pipeline_col.controls.clear()
        stage_filter = (vf_stage.value or "all").strip().lower()
        for stage in STAGES:
            if stage_filter != "all" and stage_filter != stage:
                continue
            stage_items = [o for o in opps if str(o.get("stage", "new")) == stage]
            col = ft.Column(spacing=6)
            for o in stage_items[:8]:
                col.controls.append(
                    panel(
                        ft.Column(
                            [
                                ft.Text(o.get("title", "—"), color=P("text"), size=12, weight=ft.FontWeight.W_600),
                                ft.Text(f"{currency}{float(o.get('value',0) or 0):,.2f} · close {o.get('expected_close','—')}", color=P("muted"), size=11),
                            ],
                            spacing=2,
                        ),
                        padding=10,
                    )
                )
            if not col.controls:
                col.controls.append(_empty_state("No items", "Add an opportunity to populate this stage."))
            pipeline_col.controls.append(
                panel(
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    status_badge(STAGE_LABELS[stage], color=_stage_color(stage)),
                                    ft.Text(str(len(stage_items)), color=P("muted"), size=11),
                                ],
                                spacing=8,
                            ),
                            col,
                        ],
                        spacing=8,
                    ),
                    padding=10,
                )
            )

        activity_col.controls.clear()
        opp_map = {int(o.get("id")): o for o in opps if o.get("id") is not None}
        sorted_acts = sorted(acts, key=lambda a: str(a.get("due_date", "9999-12-31")))
        activity_filter = (vf_activity.value or "all").strip().lower()
        if activity_filter == "open":
            sorted_acts = [a for a in sorted_acts if str(a.get("status", "open")).lower() == "open"]
        elif activity_filter == "done":
            sorted_acts = [a for a in sorted_acts if str(a.get("status", "open")).lower() == "done"]
        elif activity_filter == "overdue":
            sorted_acts = [a for a in sorted_acts if _is_overdue(a)]
        elif activity_filter == "due_today":
            sorted_acts = [a for a in sorted_acts if _is_due_today(a)]
        elif activity_filter == "this_week":
            sorted_acts = [a for a in sorted_acts if _is_this_week(a)]
        for a in sorted_acts[:40]:
            st = str(a.get("status", "open")).lower()
            due = str(a.get("due_date", ""))
            opp = opp_map.get(int(a.get("opportunity_id") or 0))
            overdue = False
            try:
                overdue = st == "open" and due and date.fromisoformat(due) < date.today()
            except Exception:
                pass
            badge_color = RED if overdue else (GREEN if st == "done" else BLUE)
            activity_col.controls.append(
                panel(
                    ft.Row(
                        [
                            status_badge(st.upper(), color=badge_color),
                            ft.Column(
                                [
                                    ft.Text(f"{str(a.get('type','')).title()} · {a.get('summary','')}", color=P("text"), size=12),
                                    ft.Text(f"Due {due or '—'} · Opportunity: {opp.get('title','—') if opp else '—'} · Owner: {a.get('owner','—')}", color=P("muted"), size=11),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                                tooltip="Mark done",
                                icon_color=GREEN,
                                visible=st == "open",
                                on_click=lambda e, aid=int(a.get("id") or 0): _mark_done(aid),
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=10,
                )
            )
        if not activity_col.controls:
            activity_col.controls.append(
                _empty_state(
                    "No activities yet",
                    "Schedule Activity to create the first next action.",
                    ft.Icons.EVENT_NOTE_OUTLINED,
                )
            )

    def _kpi(label: str, value: str, accent: str) -> ft.Control:
        return ft.Container(
            width=190,
            content=panel(
                ft.Column(
                    [
                        ft.Text(label, color=P("muted"), size=11),
                        ft.Text(value, color=accent, size=18, weight=ft.FontWeight.W_600),
                    ],
                    spacing=2,
                    tight=True,
                ),
                padding=10,
            ),
        )

    def _add_contact(_):
        _clear_feedback()
        name = (c_name.value or "").strip()
        if not name:
            err_t.value = "Contact name is required."
            page.update()
            return
        store = _load()
        contacts = store.get("contacts", [])
        contacts.append(
            {
                "id": _next_id(contacts),
                "name": name,
                "company": (c_company.value or "").strip(),
                "email": (c_email.value or "").strip(),
                "phone": (c_phone.value or "").strip(),
                "created_at": datetime.now().isoformat(),
                "created_by": uname,
            }
        )
        store["contacts"] = contacts
        _save(store)
        c_name.value = ""
        c_company.value = ""
        c_email.value = ""
        c_phone.value = ""
        ok_t.value = "Business partner added."
        _render()
        page.update()

    def _add_opportunity(_):
        _clear_feedback()
        title = (o_title.value or "").strip()
        if not title:
            err_t.value = "Opportunity name is required."
            page.update()
            return
        try:
            value = float(o_value.value or 0.0)
        except Exception:
            err_t.value = "Estimated value must be numeric."
            page.update()
            return
        store = _load()
        opps = store.get("opportunities", [])
        opps.append(
            {
                "id": _next_id(opps),
                "title": title,
                "contact_id": int(o_contact.value) if o_contact.value else None,
                "value": value,
                "stage": (o_stage.value or "new").strip().lower(),
                "expected_close": (o_close.value or "").strip(),
                "created_at": datetime.now().isoformat(),
                "created_by": uname,
            }
        )
        store["opportunities"] = opps
        _save(store)
        o_title.value = ""
        o_value.value = "0.00"
        o_close.value = str(date.today())
        ok_t.value = "Opportunity added."
        _render()
        page.update()

    def _add_activity(_):
        _clear_feedback()
        summary = (a_summary.value or "").strip()
        if not summary:
            err_t.value = "Activity summary is required."
            page.update()
            return
        store = _load()
        acts = store.get("activities", [])
        acts.append(
            {
                "id": _next_id(acts),
                "opportunity_id": int(a_opp.value) if a_opp.value else None,
                "type": (a_type.value or "todo").strip().lower(),
                "summary": summary,
                "due_date": (a_due.value or str(date.today())).strip(),
                "status": "open",
                "owner": uname,
                "created_at": datetime.now().isoformat(),
            }
        )
        store["activities"] = acts
        _save(store)
        a_summary.value = ""
        a_due.value = str(date.today())
        ok_t.value = "Activity scheduled."
        _render()
        page.update()

    def _mark_done(activity_id: int):
        store = _load()
        acts = store.get("activities", [])
        for a in acts:
            if int(a.get("id") or 0) == activity_id:
                a["status"] = "done"
                a["done_at"] = datetime.now().isoformat()
                break
        store["activities"] = acts
        _save(store)
        _render()
        page.update()

    range_label_map = {
        "today": "Today",
        "7d": "Last 7 days",
        "30d": "Last 30 days",
        "all": "All time",
    }

    def _item_created(item: dict) -> date | None:
        raw = str(item.get("created_at") or "").strip()
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        except Exception:
            return None

    def _in_range(item: dict, range_key: str) -> bool:
        rk = (range_key or "30d").strip().lower()
        if rk == "all":
            return True
        cd = _item_created(item)
        if cd is None:
            return False
        today_d = date.today()
        if rk == "today":
            return cd == today_d
        if rk == "7d":
            return cd >= today_d - timedelta(days=7)
        if rk == "30d":
            return cd >= today_d - timedelta(days=30)
        return True

    def _crm_rows(cat: str, range_key: str) -> list[list[str]]:
        store = _load()
        contacts = store.get("contacts", [])
        opps = store.get("opportunities", [])
        acts = store.get("activities", [])
        cat_n = (cat or "overview").strip().lower()
        fc = [c for c in contacts if _in_range(c, range_key)]
        fo = [o for o in opps if _in_range(o, range_key)]
        fa = [a for a in acts if _in_range(a, range_key)]
        if cat_n == "contacts":
            return [["ID", "Name", "Company", "Email", "Phone", "Created"]] + [
                [
                    str(c.get("id", "")),
                    str(c.get("name", "")),
                    str(c.get("company", "")),
                    str(c.get("email", "")),
                    str(c.get("phone", "")),
                    str(c.get("created_at", "")),
                ]
                for c in fc
            ]
        if cat_n == "opportunities":
            return [["ID", "Title", "Contact ID", "Value", "Stage", "Expected close", "Created"]] + [
                [
                    str(o.get("id", "")),
                    str(o.get("title", "")),
                    str(o.get("contact_id", "") or ""),
                    str(o.get("value", "")),
                    str(o.get("stage", "")),
                    str(o.get("expected_close", "")),
                    str(o.get("created_at", "")),
                ]
                for o in fo
            ]
        if cat_n == "activities":
            opp_map = {int(o.get("id")): o for o in opps if o.get("id") is not None}
            return [["ID", "Type", "Summary", "Due", "Status", "Owner", "Opportunity", "Created"]] + [
                [
                    str(a.get("id", "")),
                    str(a.get("type", "")),
                    str(a.get("summary", "")),
                    str(a.get("due_date", "")),
                    str(a.get("status", "")),
                    str(a.get("owner", "")),
                    str((opp_map.get(int(a.get("opportunity_id") or 0)) or {}).get("title", "")),
                    str(a.get("created_at", "")),
                ]
                for a in fa
            ]
        if cat_n == "pipeline":
            rows = [["Stage", "Label", "Count", "Total value"]]
            for st in STAGES:
                items = [o for o in fo if str(o.get("stage", "new")).strip().lower() == st]
                total = sum(float(x.get("value", 0) or 0) for x in items)
                rows.append([st, STAGE_LABELS.get(st, st), str(len(items)), f"{currency}{total:,.2f}"])
            return rows
        open_v = sum(float(o.get("value", 0) or 0) for o in fo if str(o.get("stage", "")).strip().lower() not in ("won", "lost"))
        won_v = sum(float(o.get("value", 0) or 0) for o in fo if str(o.get("stage", "")).strip().lower() == "won")
        return [
            ["Metric", "Value"],
            ["Contacts (in range)", str(len(fc))],
            ["Opportunities (in range)", str(len(fo))],
            ["Activities (in range)", str(len(fa))],
            ["Pipeline value (open stages)", f"{currency}{open_v:,.2f}"],
            ["Won value (in range)", f"{currency}{won_v:,.2f}"],
        ]

    def _report_summary(rows: list[list[str]]) -> dict:
        return {"records": max(0, len(rows) - 1), "cols": len(rows[0]) if rows else 0}

    def _export_table_ncols(rows: list[list[str]]) -> int:
        if not rows:
            return 1
        return max(len(r) for r in rows)

    def _to_docx(rows: list[list[str]]) -> bytes:
        try:
            from docx import Document
        except ImportError as ex:
            raise RuntimeError("Word export requires python-docx.") from ex
        doc = Document()
        doc.add_heading("CRM workspace report", level=1)
        cat = (r_category.value or "overview").strip().lower()
        rng_label = range_label_map.get((r_range.value or "30d").strip().lower(), "Last 30 days")
        doc.add_paragraph(
            f"Category: {cat} | Range: {rng_label} | "
            f"Generated: {format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)}) | By: {uname}"
        )
        stats = _report_summary(rows)
        doc.add_paragraph(f"Summary — rows: {stats['records']}, columns: {stats['cols']}")
        ncols = _export_table_ncols(rows)
        if rows:
            table = doc.add_table(rows=len(rows), cols=ncols)
            table.style = "Light Grid Accent 1"
            for ri, r in enumerate(rows):
                for ci in range(ncols):
                    table.rows[ri].cells[ci].text = str(r[ci]) if ci < len(r) else ""
        bio = BytesIO()
        doc.save(bio)
        return bio.getvalue()

    def _to_xlsx(rows: list[list[str]]) -> bytes:
        try:
            from openpyxl import Workbook
        except ImportError as ex:
            raise RuntimeError("Excel export requires openpyxl.") from ex
        wb = Workbook()
        ws = wb.active
        ws.title = "CRM Report"
        cat = (r_category.value or "overview").strip().lower()
        rng_label = range_label_map.get((r_range.value or "30d").strip().lower(), "Last 30 days")
        ws.append(["Category", cat])
        ws.append(["Date range", rng_label])
        ws.append(["Generated at", f"{format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)})"])
        ws.append(["Generated by", uname])
        ws.append([])
        stats = _report_summary(rows)
        ws.append(["Summary", "Row count", str(stats["records"])])
        ws.append([])
        for r in rows:
            ws.append(list(r))
        bio = BytesIO()
        wb.save(bio)
        return bio.getvalue()

    def _to_pptx(rows: list[list[str]]) -> bytes:
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
        except ImportError as ex:
            raise RuntimeError("PowerPoint export requires python-pptx.") from ex
        prs = Presentation()
        cat = (r_category.value or "overview").strip().lower()
        rng_label = range_label_map.get((r_range.value or "30d").strip().lower(), "Last 30 days")
        stats = _report_summary(rows)
        s1 = prs.slides.add_slide(prs.slide_layouts[5])
        s1.shapes.title.text = "CRM workspace report"
        b = s1.shapes.add_textbox(Inches(0.6), Inches(1.2), Inches(12.0), Inches(1.0))
        b.text_frame.text = f"{cat} | {rng_label} | {format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)})"
        s2 = prs.slides.add_slide(prs.slide_layouts[5])
        s2.shapes.title.text = "Summary"
        sb = s2.shapes.add_textbox(Inches(0.6), Inches(1.2), Inches(12.0), Inches(2.5))
        sb.text_frame.word_wrap = True
        sb.text_frame.text = f"Generated by: {uname}\nRows: {stats['records']}"
        s3 = prs.slides.add_slide(prs.slide_layouts[5])
        s3.shapes.title.text = "Data preview"
        tb = s3.shapes.add_textbox(Inches(0.6), Inches(1.0), Inches(12.0), Inches(5.8))
        tf = tb.text_frame
        tf.word_wrap = True
        preview = rows[:22]
        if not preview:
            tf.text = "No rows for this scope."
        else:
            tf.text = ""
            for i, r in enumerate(preview):
                line = " | ".join(str(x) for x in r)
                if i == 0:
                    tf.text = line
                else:
                    p = tf.add_paragraph()
                    p.text = line
                    p.font.size = Pt(11)
        bio = BytesIO()
        prs.save(bio)
        return bio.getvalue()

    async def _export_report(_):
        report_err_t.value = ""
        report_ok_t.value = ""
        cat = (r_category.value or "overview").strip().lower()
        rng = (r_range.value or "30d").strip().lower()
        fmt = (r_format.value or "excel").strip().lower()
        rows = _crm_rows(cat, rng)
        try:
            if fmt == "word":
                data = _to_docx(rows)
                ext = ".docx"
            elif fmt == "powerpoint":
                data = _to_pptx(rows)
                ext = ".pptx"
            else:
                data = _to_xlsx(rows)
                ext = ".xlsx"
        except Exception as ex:
            report_err_t.value = str(ex)
            page.update()
            return
        fname = f"crm_report_{cat}_{datetime.now().strftime('%Y%m%d_%H%M')}{ext}"
        try:
            await save_file_to_user(
                page,
                dialog_title="Save CRM report",
                file_name=fname,
                source_bytes=data,
            )
            report_ok_t.value = f"Report ready ({ext})."
        except Exception as ex:
            report_err_t.value = str(ex)
        page.update()

    def _save_preset(_):
        report_err_t.value = ""
        report_ok_t.value = ""
        name = (p_name.value or "").strip()
        if not name:
            report_err_t.value = "Preset name is required."
            page.update()
            return
        store = _load()
        presets = store.get("report_presets", [])
        payload = {
            "name": name,
            "category": (r_category.value or "overview").strip().lower(),
            "range": (r_range.value or "30d").strip().lower(),
            "format": (r_format.value or "excel").strip().lower(),
            "updated_at": datetime.now().isoformat(),
        }
        existing = next((p for p in presets if str(p.get("name", "")).strip().lower() == name.lower()), None)
        if existing:
            existing.update(payload)
            report_ok_t.value = "Preset updated."
        else:
            payload["id"] = _next_id(presets)
            presets.append(payload)
            report_ok_t.value = "Preset saved."
        store["report_presets"] = presets
        _save(store)
        p_name.value = ""
        _refresh_dropdowns(store)
        page.update()

    def _apply_preset(_):
        report_err_t.value = ""
        report_ok_t.value = ""
        if not p_pick.value:
            report_err_t.value = "Select a saved preset."
            page.update()
            return
        store = _load()
        presets = store.get("report_presets", [])
        preset = next((p for p in presets if str(p.get("id")) == str(p_pick.value)), None)
        if not preset:
            report_err_t.value = "Preset not found."
            page.update()
            return
        r_category.value = str(preset.get("category") or "overview")
        r_range.value = str(preset.get("range") or "30d")
        r_format.value = str(preset.get("format") or "excel")
        report_ok_t.value = f"Applied preset: {preset.get('name', 'Saved')}"
        page.update()

    def _delete_preset(_):
        report_err_t.value = ""
        report_ok_t.value = ""
        if not p_pick.value:
            report_err_t.value = "Select a preset to delete."
            page.update()
            return
        store = _load()
        presets = store.get("report_presets", [])
        nid = str(p_pick.value)
        new_presets = [p for p in presets if str(p.get("id")) != nid]
        if len(new_presets) == len(presets):
            report_err_t.value = "Preset not found."
            page.update()
            return
        store["report_presets"] = new_presets
        _save(store)
        p_pick.value = None
        _refresh_dropdowns(store)
        report_ok_t.value = "Preset deleted."
        page.update()

    def _refresh_view_variants():
        store = _load()
        variants = store.get("view_variants", [])
        if not variants:
            v_pick.options = [ft.DropdownOption(key="", text="No saved views yet")]
            v_pick.value = ""
        else:
            v_pick.options = [
                ft.DropdownOption(key=str(v.get("id")), text=str(v.get("name", f"View #{v.get('id')}")))
                for v in variants
            ]
            if not v_pick.value:
                v_pick.value = v_pick.options[0].key

    def _save_view_variant(_):
        view_err_t.value = ""
        view_ok_t.value = ""
        name = (v_name.value or "").strip()
        if not name:
            view_err_t.value = "Variant name is required."
            page.update()
            return
        store = _load()
        variants = store.get("view_variants", [])
        existing = next((v for v in variants if str(v.get("name", "")).strip().lower() == name.lower()), None)
        payload = {
            "name": name,
            "stage": (vf_stage.value or "all").strip().lower(),
            "activity": (vf_activity.value or "all").strip().lower(),
            "updated_at": datetime.now().isoformat(),
        }
        if existing:
            existing.update(payload)
            view_ok_t.value = "View variant updated."
        else:
            payload["id"] = _next_id(variants)
            variants.append(payload)
            view_ok_t.value = "View variant saved."
        store["view_variants"] = variants
        _save(store)
        v_name.value = ""
        _refresh_view_variants()
        page.update()

    def _apply_view_variant(_):
        view_err_t.value = ""
        view_ok_t.value = ""
        if not v_pick.value:
            view_err_t.value = "Select a saved view."
            page.update()
            return
        store = _load()
        variants = store.get("view_variants", [])
        variant = next((v for v in variants if str(v.get("id")) == str(v_pick.value)), None)
        if not variant:
            view_err_t.value = "Saved view not found."
            page.update()
            return
        vf_stage.value = str(variant.get("stage") or "all")
        vf_activity.value = str(variant.get("activity") or "all")
        view_ok_t.value = f"Applied view: {variant.get('name', 'Saved View')}"
        _render()
        page.update()

    def _delete_view_variant(_):
        view_err_t.value = ""
        view_ok_t.value = ""
        if not v_pick.value:
            view_err_t.value = "Select a saved view to delete."
            page.update()
            return
        store = _load()
        variants = store.get("view_variants", [])
        new_variants = [v for v in variants if str(v.get("id")) != str(v_pick.value)]
        if len(new_variants) == len(variants):
            view_err_t.value = "Saved view not found."
            page.update()
            return
        store["view_variants"] = new_variants
        _save(store)
        v_pick.value = None
        _refresh_view_variants()
        view_ok_t.value = "Saved view deleted."
        page.update()

    def _set_activity_filter(key: str):
        vf_activity.value = key
        _render()
        page.update()

    def _refresh_ui(_=None):
        _render()
        load_tab()
        page.update()

    partners_header = table_header(
        [
            ft.Text("Partner", color=P("muted"), size=11, weight=ft.FontWeight.W_600, width=140),
            ft.Text("Company / contact", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=True),
        ]
    )

    TABS = [
        ("overview", "Overview"),
        ("partners", "Partners"),
        ("pipeline", "Pipeline"),
        ("activities", "Activities"),
        ("reports", "Reports"),
    ]
    _tab_keys = {k for k, _ in TABS}
    if initial_tab and initial_tab in _tab_keys:
        active_tab[0] = initial_tab

    def _form_row(items: list, *, h_scroll: bool = False) -> ft.Row:
        """HR-style rows: never wrap=True inside ListView (web mis-measures → grey slab)."""
        kw: dict = {
            "spacing": 10,
            "wrap": False,
            "vertical_alignment": ft.CrossAxisAlignment.START,
            "alignment": ft.MainAxisAlignment.START,
        }
        if h_scroll:
            kw["scroll"] = ft.ScrollMode.AUTO
        return ft.Row(items, **kw)

    def _crm_card(title: str, subtitle: str, children: list) -> ft.Container:
        return panel(
            ft.Column(
                [
                    ft.Text(title, color=P("text"), size=13, weight=ft.FontWeight.W_600),
                    ft.Text(subtitle, color=P("muted"), size=12),
                    *children,
                ],
                spacing=10,
                tight=True,
                expand=False,
                horizontal_alignment=ft.CrossAxisAlignment.START,
            ),
            padding=14,
            expand=False,
        )

    def load_tab():
        t = active_tab[0]
        body.controls.clear()
        if t == "overview":
            body.controls.extend(
                [
                    _crm_card(
                        "Workspace snapshot",
                        "Key counts and how opportunities are distributed across stages.",
                        [kpi_host, process_host],
                    ),
                    _crm_card(
                        "Filters & saved views",
                        "Save and apply combinations of stage and activity filters. Worklist shortcuts jump to common slices.",
                        [
                            _form_row([vf_stage, vf_activity], h_scroll=True),
                            _form_row(
                                [
                                    v_pick,
                                    ft.OutlinedButton(
                                        "Apply view",
                                        icon=ft.Icons.VISIBILITY_OUTLINED,
                                        on_click=_apply_view_variant,
                                    ),
                                    ft.OutlinedButton(
                                        "Delete view",
                                        icon=ft.Icons.DELETE_OUTLINE,
                                        on_click=_delete_view_variant,
                                    ),
                                ],
                                h_scroll=True,
                            ),
                            _form_row(
                                [
                                    v_name,
                                    ft.OutlinedButton(
                                        "Save view",
                                        icon=ft.Icons.SAVE_OUTLINED,
                                        on_click=_save_view_variant,
                                    ),
                                ],
                            ),
                            _form_row([view_err_t, view_ok_t]),
                            worklist_host,
                        ],
                    ),
                ]
            )
        elif t == "partners":
            body.controls.extend(
                [
                    _crm_card(
                        "Add business partner",
                        "Account name, company, and how to reach them — same pattern as HR employee intake.",
                        [
                            _form_row([c_name, c_company]),
                            _form_row([c_email, c_phone]),
                            _form_row(
                                [
                                    btn_primary(
                                        "Add business partner",
                                        icon=ft.Icons.PERSON_ADD_ALT_1_OUTLINED,
                                        on_click=_add_contact,
                                        color=PRIMARY,
                                    ),
                                    err_t,
                                    ok_t,
                                ],
                            ),
                        ],
                    ),
                    divider(),
                    partner_count_t,
                    partners_header,
                    contacts_col,
                ]
            )
        elif t == "pipeline":
            body.controls.extend(
                [
                    _crm_card(
                        "New opportunity",
                        "Link the deal to a partner, set stage, value, and expected close date.",
                        [
                            _form_row([o_title, o_contact, o_value], h_scroll=True),
                            _form_row(
                                [
                                    o_stage,
                                    o_close,
                                    btn_primary(
                                        "Create opportunity",
                                        icon=ft.Icons.ADD_CHART_OUTLINED,
                                        on_click=_add_opportunity,
                                        color=BLUE,
                                    ),
                                ],
                                h_scroll=True,
                            ),
                            _form_row([err_t, ok_t]),
                        ],
                    ),
                    divider(),
                    ft.Text("Opportunity pipeline", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Stages respect the filters set on Overview. Add opportunities here or from the form above.",
                        color=P("muted"),
                        size=12,
                    ),
                    pipeline_col,
                ]
            )
        elif t == "activities":
            body.controls.extend(
                [
                    _crm_card(
                        "Schedule activity",
                        "Tie follow-ups to an opportunity with type, summary, and due date.",
                        [
                            _form_row([a_opp, a_type, a_due], h_scroll=True),
                            _form_row(
                                [
                                    a_summary,
                                    btn_primary(
                                        "Schedule activity",
                                        icon=ft.Icons.EVENT_NOTE_OUTLINED,
                                        on_click=_add_activity,
                                        color=GREEN,
                                    ),
                                ],
                                h_scroll=True,
                            ),
                            _form_row([err_t, ok_t]),
                        ],
                    ),
                    divider(),
                    ft.Text("Activity list", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Activity filters from Overview apply here.",
                        color=P("muted"),
                        size=12,
                    ),
                    activity_col,
                ]
            )
        else:
            body.controls.append(
                _crm_card(
                    "Export reports",
                    "Choose category, date range, and format. Save presets for repeat exports.",
                    [
                        _form_row([r_category, r_range, r_format], h_scroll=True),
                        _form_row([p_name, p_pick], h_scroll=True),
                        _form_row(
                            [
                                btn_primary(
                                    "Export report",
                                    icon=ft.Icons.FILE_DOWNLOAD_OUTLINED,
                                    on_click=lambda _: page.run_task(_export_report),
                                    color=BLUE,
                                ),
                                ft.OutlinedButton(
                                    "Save preset",
                                    icon=ft.Icons.BOOKMARK_ADD_OUTLINED,
                                    on_click=_save_preset,
                                ),
                                ft.OutlinedButton(
                                    "Apply preset",
                                    icon=ft.Icons.BOOKMARK_OUTLINED,
                                    on_click=_apply_preset,
                                ),
                                ft.OutlinedButton(
                                    "Delete preset",
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    on_click=_delete_preset,
                                ),
                            ],
                            h_scroll=True,
                        ),
                        _form_row([report_err_t, report_ok_t]),
                    ],
                )
            )

    def build_tabs():
        tabs_row.controls.clear()
        for key, label in TABS:
            tabs_row.controls.append(
                tab_btn(
                    label,
                    active_tab[0] == key,
                    lambda e, kk=key: switch_tab(kk),
                )
            )

    def switch_tab(k: str):
        active_tab[0] = k
        build_tabs()
        _render()
        load_tab()
        page.update()

    _refresh_view_variants()
    _render()
    build_tabs()
    load_tab()

    return ft.Column(
        [
            section_title("CRM", "Partners, pipeline, activities, and exports."),
            ft.Row(
                [
                    ft.OutlinedButton(
                        "Refresh",
                        icon=ft.Icons.REFRESH_OUTLINED,
                        on_click=_refresh_ui,
                    ),
                ],
                spacing=10,
                wrap=False,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            divider(),
            panel(tabs_row, padding=0, expand=False),
            body,
        ],
        spacing=14,
        tight=True,
        expand=False,
    )
