import flet as ft
import math
import os
import traceback
from datetime import date, datetime
from html import escape as html_escape
from io import BytesIO
from urllib.parse import quote
from flet import canvas as cv
from ui.theme import (P,
    PRIMARY, GREEN, RED, AMBER, BLUE, WHITE,
    field, date_field, dropdown, btn_primary, btn_outline,
    btn_ghost, divider, section_title, status_badge, table_header,
    tab_btn, panel, themed_dropdown,
)
from services.services import (
    AccountsService,
    AuthService,
    ExpenseLimitService,
    FinanceService,
    HRService,
    InvoiceService,
    UserManagementService,
)
from services.reporting import (
    ReportingService,
    analytics_rows_to_csv_bytes,
    analytics_run_to_json_bytes,
    build_export_file_name,
    build_report_metadata,
    canonical_report_row,
)
from ui.flet_files import launch_html_print_window, pick_needs_file_bytes, save_file_to_user
from ui.direct_upload import (
    direct_upload_enabled,
    open_direct_upload_bridge,
    create_upload_session,
)
from utils.file_limits import DOCUMENT_MAX_BYTES
from ui.timezone_utils import format_now, timezone_label
from models.models import ROLES, ROLE_LABELS, EXPENSE_CATEGORIES, DOCUMENT_AGENDAS
from database.db import ExpenseRow, get_session


def build_accounts(
    svc: AccountsService,
    page: ft.Page,
    currency="$",
    limit_svc: ExpenseLimitService = None,
    user_svc: UserManagementService = None,
    auth: AuthService = None,
    hr_svc: HRService = None,
    inv_svc: InvoiceService = None,
    finance_svc: FinanceService | None = None,
    initial_tab: str | None = None,
) -> ft.Column:
    active_tab = ["chart"]
    view_mode_state = {"value": "graph_details"}
    reporting_svc = ReportingService(auth)
    # Scroll is owned by app shell ListView; avoid nested scroll + expand fights (gray slab).
    content    = ft.Column(
        spacing=10,
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.START,
    )
    tabs_row = ft.Row(
        spacing=0,
        wrap=False,
        scroll=ft.ScrollMode.AUTO,
        vertical_alignment=ft.CrossAxisAlignment.START,
        alignment=ft.MainAxisAlignment.START,
    )
    err_t      = ft.Text("", color=RED,   size=12)
    ok_t       = ft.Text("", color=GREEN, size=12)

    TABS = [
        ("chart",       "Chart of Accounts"),
        ("limits",      "Expense Limits"),
        ("journal",     "Journal Entries"),
        ("bills",       "Bills (Payable)"),
        ("claims",      "Expense Claims"),
        ("documents",   "Documents"),
        ("bank",        "Bank Accounts"),
        ("budgets",     "Budgets"),
        ("assets",      "Assets"),
        ("reports",     "Reports"),
        ("owe_owed",    "Owe & Owed"),
    ]

    def switch(tab):
        active_tab[0] = tab
        build_tabs()
        load_content()
        page.update()

    view_mode_dd = themed_dropdown(
        label="Accounts View Preset",
        options=[
            ft.DropdownOption(key="graph_details", text="Analyst: Graphs + Details"),
            ft.DropdownOption(key="details_graph", text="Audit: Details + Charts"),
            ft.DropdownOption(key="dashboard_details", text="Manager: Speedometer Dashboard + Details"),
            ft.DropdownOption(key="dashboard_only", text="Executive: Speedometer Dashboard"),
        ],
        value="graph_details",
        expand=False,
        width=340,
    )

    def _on_view_mode_change(_):
        view_mode_state["value"] = view_mode_dd.value or "graph_details"
        load_content()
        page.update()

    view_mode_dd.on_select = _on_view_mode_change

    def build_tabs():
        tabs_row.controls.clear()
        for key, label in TABS:
            tabs_row.controls.append(
                tab_btn(label, active_tab[0] == key,
                        lambda e, k=key: switch(k)))

    def _canonical_pl() -> tuple[dict, bool]:
        """
        Canonical P&L source for UI consistency.
        AccountsService now serves finance-aligned values when finance is bound.
        """
        pl = dict(svc.profit_and_loss())
        return pl, str(pl.get("source", "")) == "finance"

    def _accounts_dashboard_panel() -> ft.Control:
        pl, _ = _canonical_pl()
        bs = svc.balance_sheet()
        rev = float(pl.get("revenue", 0) or 0)
        exp = float(pl.get("expenses", 0) or 0)
        net = float(pl.get("net", 0) or 0)
        assets = float(bs.get("assets", 0) or 0)
        liab = float(bs.get("liabilities", 0) or 0)
        equity = float(bs.get("equity", 0) or 0)
        base = max(abs(rev), abs(exp), abs(net), abs(assets), abs(liab), abs(equity), 1.0)

        def _speedo_card(label: str, value: float, accent: str, icon) -> ft.Control:
            p = min(1.0, max(0.0, abs(value) / base))
            w, h = 110.0, 70.0
            cx, cy = w / 2, h * 0.88
            r = 34.0
            gauge = cv.Canvas(
                width=w,
                height=h,
                shapes=[
                    cv.Arc(
                        cx - r, cy - r, 2 * r, 2 * r,
                        start_angle=math.pi,
                        sweep_angle=math.pi,
                        paint=ft.Paint(
                            color=P("accent"),
                            stroke_width=8,
                            style=ft.PaintingStyle.STROKE,
                            stroke_cap=ft.StrokeCap.ROUND,
                        ),
                    ),
                    cv.Arc(
                        cx - r, cy - r, 2 * r, 2 * r,
                        start_angle=math.pi,
                        sweep_angle=math.pi * p,
                        paint=ft.Paint(
                            color=accent,
                            stroke_width=8,
                            style=ft.PaintingStyle.STROKE,
                            stroke_cap=ft.StrokeCap.ROUND,
                        ),
                    ),
                ],
            )
            return ft.Container(
                content=ft.Column(
                    [
                        ft.Row([ft.Icon(icon, color=accent, size=14), ft.Text(label, color=P("muted"), size=10)], spacing=6),
                        gauge,
                        ft.Text(f"{currency}{value:,.2f}", color=accent, size=14, weight=ft.FontWeight.BOLD),
                    ],
                    spacing=2,
                    tight=True,
                ),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.all(10),
            )

        return panel(
            ft.ResponsiveRow(
                [
                    ft.Container(
                        col={"sm": 6, "md": 3},
                        content=_speedo_card("Revenue", rev, GREEN, ft.Icons.TRENDING_UP_OUTLINED),
                    ),
                    ft.Container(
                        col={"sm": 6, "md": 3},
                        content=_speedo_card("Expenses", exp, RED, ft.Icons.MONEY_OFF_CSRED_OUTLINED),
                    ),
                    ft.Container(
                        col={"sm": 6, "md": 3},
                        content=_speedo_card("Net After Expenses", net, BLUE if net >= 0 else RED, ft.Icons.INSIGHTS_OUTLINED),
                    ),
                    ft.Container(
                        col={"sm": 6, "md": 3},
                        content=_speedo_card("Assets", assets, GREEN, ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED),
                    ),
                ],
                spacing=8,
                run_spacing=8,
            ),
            padding=12,
        )

    def _accounts_graph_panel() -> ft.Control:
        pl, _ = _canonical_pl()
        bs = svc.balance_sheet()
        rev = float(pl.get("revenue", 0) or 0)
        exp = float(pl.get("expenses", 0) or 0)
        net = float(pl.get("net", 0) or 0)
        pl_from_ops = finance_svc is not None
        assets = float(bs.get("assets", 0) or 0)
        liab = float(bs.get("liabilities", 0) or 0)
        equity = float(bs.get("equity", 0) or 0)
        vals = [abs(rev), abs(exp), abs(net), abs(assets), abs(liab), abs(equity)]
        max_v = max(vals + [1.0])
        chart_w = 360.0

        def _axis_row() -> ft.Control:
            return ft.Row(
                [
                    ft.Text("0", color=P("muted"), size=9),
                    ft.Text(f"{currency}{(max_v*0.25):,.0f}", color=P("muted"), size=9),
                    ft.Text(f"{currency}{(max_v*0.5):,.0f}", color=P("muted"), size=9),
                    ft.Text(f"{currency}{(max_v*0.75):,.0f}", color=P("muted"), size=9),
                    ft.Text(f"{currency}{max_v:,.0f}", color=P("muted"), size=9),
                ],
                spacing=18,
            )

        def _metric_bar(label: str, value: float, color: str) -> ft.Control:
            bar_w = max(6.0, (abs(value) / max_v) * chart_w) if value else 6.0
            return ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(label, color=P("text"), size=10, expand=True),
                            ft.Text(f"{currency}{value:,.2f}", color=P("muted"), size=10),
                        ],
                        spacing=6,
                    ),
                    ft.Stack(
                        [
                            ft.Container(
                                width=chart_w,
                                height=12,
                                bgcolor=P("accent"),
                                border_radius=6,
                            ),
                            ft.Container(
                                width=bar_w,
                                height=12,
                                bgcolor=color,
                                border_radius=6,
                            ),
                        ],
                        height=12,
                    ),
                ],
                spacing=4,
            )

        def _section(title: str, metrics: list[tuple[str, float, str]]) -> ft.Control:
            return ft.Container(
                content=ft.Column(
                    [
                        ft.Text(title, color=P("text"), size=12, weight=ft.FontWeight.W_600),
                        _axis_row(),
                        *[_metric_bar(lbl, val, clr) for lbl, val, clr in metrics],
                    ],
                    spacing=8,
                ),
                bgcolor=P("surface"),
                border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.all(10),
            )

        return ft.Container(
            content=ft.Column(
                [
                    ft.Text("Accounts Analytics Chart", color=P("text"), size=13, weight=ft.FontWeight.BOLD),
                    ft.Text("Standardized horizontal bar analysis for P&L and Balance Sheet.", color=P("muted"), size=11),
                    *(
                        [
                            ft.Text(
                                "P&L bars use Finance (sales & expenses) because revenue/expense GL balances are still zero.",
                                color=P("muted"),
                                size=10,
                            ),
                        ]
                        if pl_from_ops
                        else []
                    ),
                    ft.Row(
                        [
                            ft.Container(
                                content=ft.Row(
                                    [ft.Container(width=10, height=10, border_radius=2, bgcolor=GREEN), ft.Text("Positive/Asset", color=P("muted"), size=10)],
                                    spacing=6,
                                ),
                                bgcolor=P("accent"),
                                border_radius=8,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                            ),
                            ft.Container(
                                content=ft.Row(
                                    [ft.Container(width=10, height=10, border_radius=2, bgcolor=RED), ft.Text("Expense/Liability", color=P("muted"), size=10)],
                                    spacing=6,
                                ),
                                bgcolor=P("accent"),
                                border_radius=8,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                            ),
                            ft.Container(
                                content=ft.Row(
                                    [ft.Container(width=10, height=10, border_radius=2, bgcolor=BLUE), ft.Text("Equity/Net", color=P("muted"), size=10)],
                                    spacing=6,
                                ),
                                bgcolor=P("accent"),
                                border_radius=8,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                            ),
                        ],
                        spacing=8,
                    ),
                    _section(
                        "P&L Metrics",
                        [
                            ("Revenue", rev, GREEN),
                            ("Expenses", exp, RED),
                            ("Net After Expenses", net, BLUE if net >= 0 else RED),
                        ],
                    ),
                    _section(
                        "Balance Sheet Metrics",
                        [
                            ("Assets", assets, GREEN),
                            ("Liabilities", liab, RED),
                            ("Equity", equity, BLUE),
                        ],
                    ),
                ],
                spacing=10,
            ),
            bgcolor=P("card"),
            border=ft.Border.all(1, P("border")),
            border_radius=16,
            padding=ft.Padding.all(12),
        )

    # ── Chart of Accounts ─────────────────────────────────────────────────────
    def show_chart():
        content.controls.clear()
        f_code = field("Code", "e.g. 1001", expand=False, width=120)
        f_name = field("Account Name", "e.g. Petty Cash")
        f_type = themed_dropdown(
            label="Type",
            options=[ft.DropdownOption(t) for t in
                     ["asset","liability","equity","revenue","expense"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=180,
        )
        f_curr = themed_dropdown(
            label="Currency",
            options=[ft.DropdownOption(c) for c in
                     ["USD","TZS","KES","UGX","EUR","GBP"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=130,
        )

        list_col = ft.Column(spacing=5)

        # Quick finance snapshot in Chart view (industry-standard convenience).
        bills = svc.get_bills()
        invoices = inv_svc.get_all() if inv_svc else []
        payables_total = round(
            sum(float(getattr(b, "amount", 0.0) or 0.0) for b in bills if str(getattr(b, "status", "")).lower() == "unpaid"),
            2,
        )
        receivables_total = round(
            sum(
                float(getattr(x, "total", 0.0) or 0.0)
                for x in invoices
                if str(getattr(x, "status", "")).lower() not in ("paid", "cancelled")
            ),
            2,
        )

        def refresh():
            list_col.controls.clear()
            accts = svc.get_accounts()
            if not accts:
                list_col.controls.append(
                    ft.Text("No accounts.", color=P("muted"), size=13))
                return
            for atype in ["asset","liability","equity","revenue","expense"]:
                group = [a for a in accts if a.type == atype]
                if not group: continue
                list_col.controls.append(ft.Container(
                    content=ft.Text(atype.upper(), color=PRIMARY,
                                    size=11, weight=ft.FontWeight.BOLD),
                    padding=ft.Padding.only(top=10, bottom=4)))
                for a in group:
                    bal = svc.get_account_balance(a.id)
                    bal_color = GREEN if bal >= 0 else RED
                    list_col.controls.append(ft.Container(
                        content=ft.Row([
                            ft.Text(a.code, color=P("muted"),
                                    size=12, width=70),
                            ft.Text(a.name, color=P("text"),
                                    size=13, expand=True),
                            ft.Text(a.type, color=AMBER,
                                    size=11, width=80),
                            ft.Text(f"{currency}{abs(bal):,.2f}",
                                    color=bal_color, size=13,
                                    weight=ft.FontWeight.W_500, width=110),
                        ], spacing=8),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=8,
                        padding=ft.Padding.symmetric(
                            horizontal=14, vertical=9)))

        def add_account(_):
            err_t.value = ok_t.value = ""
            code = f_code.value or ""
            name = f_name.value or ""
            atype = f_type.value
            curr = f_curr.value or "USD"
            if not code or not name or not atype:
                err_t.value = "Code, name and type required."
                page.update(); return
            try:
                svc.add_account(code, name, atype, curr)
                ok_t.value = f"✓ Account '{name}' added."
                f_code.value = f_name.value = ""
                f_type.value = f_curr.value = None
                refresh(); page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        refresh()
        content.controls.append(
            ft.Row(
                [
                    ft.Container(
                        expand=True,
                        content=ft.Container(
                            content=ft.Column(
                                [
                                    ft.Text("We Owe (Payables)", color=P("muted"), size=11),
                                    ft.Text(f"{currency}{payables_total:,.2f}", color=RED, size=20, weight=ft.FontWeight.BOLD),
                                ],
                                spacing=4,
                            ),
                            bgcolor=P("card"),
                            border=ft.Border.all(1, P("border")),
                            border_radius=10,
                            padding=ft.Padding.all(12),
                        ),
                    ),
                    ft.Container(
                        expand=True,
                        content=ft.Container(
                            content=ft.Column(
                                [
                                    ft.Text("Owed To Us (Receivables)", color=P("muted"), size=11),
                                    ft.Text(f"{currency}{receivables_total:,.2f}", color=GREEN, size=20, weight=ft.FontWeight.BOLD),
                                ],
                                spacing=4,
                            ),
                            bgcolor=P("card"),
                            border=ft.Border.all(1, P("border")),
                            border_radius=10,
                            padding=ft.Padding.all(12),
                        ),
                    ),
                    ft.Container(
                        expand=True,
                        content=ft.Container(
                            content=ft.Column(
                                [
                                    ft.Text("Details", color=P("muted"), size=11),
                                    ft.Button(
                                        "Open",
                                        icon=ft.Icons.OPEN_IN_NEW_OUTLINED,
                                        on_click=lambda _: switch("owe_owed"),
                                        style=ft.ButtonStyle(
                                            bgcolor=PRIMARY,
                                            color=P("white"),
                                            shape=ft.RoundedRectangleBorder(radius=8),
                                        ),
                                    ),
                                ],
                                spacing=8,
                            ),
                            bgcolor=P("card"),
                            border=ft.Border.all(1, P("border")),
                            border_radius=10,
                            padding=ft.Padding.all(12),
                        ),
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        )
        content.controls.append(panel(
            ft.Column([
                ft.Text("Add Account", color=P("text"), size=13,
                        weight=ft.FontWeight.W_600),
                ft.Row([f_code, f_name, f_type, f_curr], spacing=10),
                ft.Row([
                    btn_primary("Add Account",
                                icon=ft.Icons.ADD,
                                on_click=add_account,
                                color=PRIMARY),
                    err_t, ok_t,
                ], spacing=10),
            ], spacing=10),
            padding=14))
        content.controls.append(divider())
        content.controls.append(list_col)

    # ── Journal Entries ───────────────────────────────────────────────────────
    def show_journal():
        content.controls.clear()
        entries = svc.get_journal_entries()

        f_ref  = field("Reference", "e.g. JV-001", expand=False, width=150)
        f_date = date_field(page, "Date", date.today().isoformat(),
                            expand=False, width=150)
        f_desc = field("Description", "e.g. Office supplies purchase")

        lines_col = ft.Column(spacing=5)
        entry_lines = []

        accts = svc.get_accounts()
        acct_opts = [ft.DropdownOption(
            key=str(a.id), text=f"{a.code} - {a.name}") for a in accts]

        def add_line(_):
            acct_dd = themed_dropdown(
                label="Account",
                options=acct_opts,
                color=P("text"), bgcolor=P("accent"),
                border_color=P("border"),
                focused_border_color=PRIMARY,
                border_radius=8, expand=True,
            )
            f_dr = field("Debit",  "0.00",
                          keyboard=ft.KeyboardType.NUMBER,
                          expand=False, width=110)
            f_cr = field("Credit", "0.00",
                          keyboard=ft.KeyboardType.NUMBER,
                          expand=False, width=110)
            line_row = ft.Row([acct_dd, f_dr, f_cr], spacing=8)
            entry_lines.append((acct_dd, f_dr, f_cr))
            lines_col.controls.append(line_row)
            page.update()

        def post_entry(_):
            err_t.value = ok_t.value = ""
            ref  = f_ref.value or ""
            desc = f_desc.value or ""
            dt   = f_date.value or str(date.today())
            if not ref or not desc:
                err_t.value = "Reference and description required."
                page.update(); return
            if not entry_lines:
                err_t.value = "Add at least 2 lines."
                page.update(); return
            try:
                d = date.fromisoformat(dt)
            except ValueError:
                err_t.value = "Invalid date format (YYYY-MM-DD)."
                page.update(); return
            lines_data = []
            for acct_dd, f_dr, f_cr in entry_lines:
                if not acct_dd.value: continue
                lines_data.append({
                    "account_id": int(acct_dd.value),
                    "debit":  float(f_dr.value or 0),
                    "credit": float(f_cr.value or 0),
                })
            try:
                svc.create_journal_entry(ref, d, desc, lines_data)
                ok_t.value = f"✓ Journal entry '{ref}' posted."
                f_ref.value = f_desc.value = ""
                entry_lines.clear()
                lines_col.controls.clear()
                show_journal(); page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        content.controls.append(panel(
            ft.Column([
                ft.Text("New Journal Entry", color=P("text"),
                        size=13, weight=ft.FontWeight.W_600),
                ft.Row([f_ref, f_date, f_desc], spacing=10),
                ft.Text("Lines:", color=P("muted"), size=12),
                lines_col,
                ft.Row([
                    btn_ghost("+ Add Line", on_click=add_line,
                               color=PRIMARY),
                    btn_primary("Post Entry",
                                icon=ft.Icons.BOOKMARK_OUTLINED,
                                on_click=post_entry, color=PRIMARY),
                    err_t, ok_t,
                ], spacing=10),
            ], spacing=10),
            padding=14))
        content.controls.append(divider())

        for e in entries:
            content.controls.append(ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Text(e.reference, color=PRIMARY,
                                size=13, weight=ft.FontWeight.W_600,
                                expand=True),
                        ft.Text(str(e.date), color=P("muted"), size=12),
                        status_badge(
                            e.status.upper(),
                            color=GREEN if e.status == "posted" else AMBER),
                    ]),
                    ft.Text(e.description, color=P("text"), size=12),
                    ft.Row([
                        ft.Text(f"Dr: {currency}{e.total_debit:,.2f}",
                                color=RED, size=12),
                        ft.Text(f"Cr: {currency}{e.total_credit:,.2f}",
                                color=GREEN, size=12),
                    ], spacing=16),
                ], spacing=4),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=16,
                padding=ft.Padding.all(12)))

    # ── Bills ─────────────────────────────────────────────────────────────────
    def show_bills():
        content.controls.clear()
        f_num    = field("Bill #", "e.g. BILL-001",
                          expand=False, width=140)
        f_vendor = field("Vendor Name", "e.g. ABC Suppliers")
        f_amount = field("Amount", "0.00",
                          keyboard=ft.KeyboardType.NUMBER,
                          expand=False, width=130)
        f_due    = date_field(page, "Due Date", str(date.today()),
                              expand=False, width=150)

        def add_bill(_):
            err_t.value = ok_t.value = ""
            num    = f_num.value or ""
            vendor = f_vendor.value or ""
            try:
                amt = float(f_amount.value or 0)
                due = date.fromisoformat(f_due.value or str(date.today()))
            except ValueError:
                err_t.value = "Invalid amount or date."
                page.update(); return
            if not num or not vendor:
                err_t.value = "Bill # and vendor required."
                page.update(); return
            try:
                svc.add_bill(num, vendor, amt, due)
                ok_t.value = f"✓ Bill '{num}' added."
                f_num.value = f_vendor.value = f_amount.value = ""
                show_bills(); page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        bills = svc.get_bills()
        list_col = ft.Column(spacing=5)
        for b in bills:
            is_overdue = (b.due_date and b.due_date < date.today()
                          and b.status == "unpaid")
            sc = RED if is_overdue else (GREEN if b.status=="paid" else AMBER)

            def pay_fn(bid):
                def fn(_):
                    svc.pay_bill(bid)
                    show_bills(); page.update()
                return fn

            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Text(b.bill_number, color=PRIMARY, size=13,
                            weight=ft.FontWeight.W_500, expand=2),
                    ft.Text(b.vendor_name, color=P("text"),
                            size=13, expand=3),
                    ft.Text(f"{currency}{b.amount:,.2f}", color=P("text"),
                            size=13, expand=2),
                    ft.Text(str(b.due_date or "—"), color=sc,
                            size=12, expand=2),
                    status_badge(b.status.title()),
                    ft.Button(
                        "Pay", on_click=pay_fn(b.id),
                        visible=b.status == "unpaid",
                        style=ft.ButtonStyle(
                            bgcolor=GREEN, color=WHITE,
                            shape=ft.RoundedRectangleBorder(radius=6)),
                    ),
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=16,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        content.controls.append(panel(
            ft.Column([
                ft.Text("Add Bill", color=P("text"), size=13,
                        weight=ft.FontWeight.W_600),
                ft.Row([f_num, f_vendor, f_amount, f_due], spacing=10),
                ft.Row([
                    btn_primary("Add Bill", icon=ft.Icons.ADD,
                                on_click=add_bill, color=RED),
                    err_t, ok_t,
                ], spacing=10),
            ], spacing=10),
            padding=14))
        content.controls.append(divider())
        content.controls.append(list_col)

    # ── Expense Claims ───────────────────────────────────────────────────────
    def show_claims():
        content.controls.clear()
        if not hr_svc:
            content.controls.append(
                ft.Text("Expense claim service unavailable.",
                        color=RED, size=13))
            return

        claims = hr_svc.get_claims()
        employees = hr_svc.get_employees()
        emp_map = {e.id: e.full_name for e in employees}
        current_user = auth.current_user if auth else None
        list_col = ft.Column(spacing=6)

        if not claims:
            list_col.controls.append(
                ft.Text("No expense claims yet.",
                        color=P("muted"), size=13))
        else:
            list_col.controls.append(table_header([
                    ft.Text("Employee", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Title", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=3),
                    ft.Text("Category", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Amount", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Date", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Status", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=1),
                    ft.Text("Actions", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                ]))

            for claim in claims:
                sc = (GREEN if claim.status == "approved" else
                      RED if claim.status == "rejected" else AMBER)

                def approve_fn(cid):
                    def fn(_):
                        try:
                            if not current_user:
                                err_t.value = "Not logged in."
                                ok_t.value = ""
                                page.update()
                                return
                            hr_svc.approve_claim(cid, current_user.id)
                            ok_t.value = "Claim approved."
                            err_t.value = ""
                            show_claims()
                            page.update()
                        except ValueError as e:
                            err_t.value = str(e)
                            ok_t.value = ""
                            page.update()
                    return fn

                def reject_fn(cid):
                    def fn(_):
                        try:
                            hr_svc.reject_claim(cid)
                            ok_t.value = "Claim rejected."
                            err_t.value = ""
                            show_claims()
                            page.update()
                        except ValueError as e:
                            err_t.value = str(e)
                            ok_t.value = ""
                            page.update()
                    return fn

                list_col.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Text(emp_map.get(claim.employee_id, "—"),
                                color=P("text"), size=13, expand=2),
                        ft.Text(claim.title, color=P("text"),
                                size=13, expand=3),
                        ft.Text(claim.category, color=AMBER,
                                size=11, expand=2),
                        ft.Text(f"{currency}{claim.amount:,.2f}",
                                color=RED, size=13,
                                weight=ft.FontWeight.W_500, expand=2),
                        ft.Text(str(claim.date), color=P("muted"),
                                size=11, expand=2),
                        ft.Container(
                            content=status_badge(claim.status, color=sc),
                            expand=1),
                        ft.Row([
                            ft.IconButton(ft.Icons.CHECK_CIRCLE_OUTLINE,
                                          icon_color=GREEN, icon_size=16,
                                          on_click=approve_fn(claim.id),
                                          visible=claim.status == "draft"),
                            ft.IconButton(ft.Icons.CANCEL_OUTLINED,
                                          icon_color=RED, icon_size=16,
                                          on_click=reject_fn(claim.id),
                                          visible=claim.status == "draft"),
                        ], spacing=5, expand=2),
                    ], spacing=8),
                    bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                    border_radius=16,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Expense Claim Approvals", color=P("text"),
                            size=13, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Staff can submit expense claims from the HR claims screen. "
                        "Managers, accountants, and administrators should review them here.",
                        color=P("muted"), size=12),
                    ft.Row([err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=16,
            ),
            list_col,
        ]

    # ── Documents ────────────────────────────────────────────────────────────
    def show_documents():
        content.controls.clear()
        current_user = auth.current_user if auth else None
        # Native: filesystem path. Web: path is always None — use bytes + name (Flet FilePickerFile).
        picked = {"path": None, "data": None, "name": None, "session_id": None, "token": None}
        pending_download = {"doc": None}

        async def _open_direct():
            err_t.value = ok_t.value = ""
            try:
                session = create_upload_session(
                    organization_id=getattr(auth, "organization_id", None),
                    user_id=current_user.id if current_user else None,
                    file_name="account-document",
                    size_bytes=DOCUMENT_MAX_BYTES,
                    category="document",
                )
                picked["session_id"] = session["id"]
                picked["token"] = session["token"]
                picked["path"] = picked["data"] = picked["name"] = None
                file_t.value = (
                    "Direct upload opened — choose your file in the popup, "
                    "then click Upload Document."
                )
                file_t.color = AMBER
                await open_direct_upload_bridge(page, session)
            except Exception as exc:
                err_t.value = str(exc)
            page.update()

        f_title = field("Document Title", "e.g. CRDB bank slip - March")
        agenda_dd = themed_dropdown(
            label="Agenda",
            options=[ft.DropdownOption(a) for a in DOCUMENT_AGENDAS],
            value="Bank Slips",
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=180,
        )
        filter_dd = themed_dropdown(
            label="Filter",
            options=[ft.DropdownOption("All")] +
                    [ft.DropdownOption(a) for a in DOCUMENT_AGENDAS],
            value="All",
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=180,
        )
        f_notes = field("Notes", "Optional reference or description")
        file_t = ft.Text("No file selected.", color=P("muted"), size=12)
        allowed_t = ft.Text(
            "Accepted: PDF, XLS, XLSX, DOC, DOCX, PNG, JPG, JPEG",
            color=P("muted"), size=12)
        list_col = ft.Column(spacing=6)

        def refresh():
            list_col.controls.clear()
            docs = svc.get_documents(filter_dd.value or "All")
            if not docs:
                list_col.controls.append(
                    ft.Text("No documents uploaded yet.",
                            color=P("muted"), size=13))
                return
            list_col.controls.append(table_header([
                    ft.Text("Title", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=3),
                    ft.Text("Agenda", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("File", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=3),
                    ft.Text("Date", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("", color=P("muted"), size=11, expand=1),
                ]))

            for doc in docs:
                def download_fn(d):
                    def fn(_):
                        pending_download["doc"] = d
                        page.run_task(_do_save)
                    return fn

                def delete_fn(did):
                    def fn(_):
                        try:
                            svc.delete_document(did)
                            ok_t.value = "Document deleted."
                            err_t.value = ""
                            refresh()
                            page.update()
                        except ValueError as e:
                            err_t.value = str(e)
                            ok_t.value = ""
                            page.update()
                    return fn

                list_col.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Column([
                            ft.Text(doc.title, color=P("text"), size=13,
                                    weight=ft.FontWeight.W_500),
                            ft.Text(doc.notes or "—", color=P("muted"),
                                    size=10, overflow=ft.TextOverflow.ELLIPSIS),
                        ], expand=3, spacing=1),
                        ft.Text(doc.agenda, color=AMBER, size=12, expand=2),
                        ft.Column([
                            ft.Text(doc.file_name, color=P("text"), size=12,
                                    overflow=ft.TextOverflow.ELLIPSIS),
                            ft.Text(os.path.abspath(doc.stored_path),
                                    color=P("muted"), size=10,
                                    overflow=ft.TextOverflow.ELLIPSIS),
                        ], expand=3, spacing=1),
                        ft.Text(doc.created_at.strftime("%Y-%m-%d"),
                                color=P("muted"), size=11, expand=2),
                        ft.Row([
                            ft.IconButton(ft.Icons.DOWNLOAD_OUTLINED,
                                          icon_color=BLUE, icon_size=16,
                                          tooltip="Download",
                                          on_click=download_fn(doc)),
                            ft.IconButton(ft.Icons.DELETE_OUTLINE,
                                          icon_color=RED, icon_size=16,
                                          tooltip="Delete",
                                          on_click=delete_fn(doc.id)),
                        ], spacing=0, expand=1),
                    ], spacing=8),
                    bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        async def _do_pick():
            use_data = pick_needs_file_bytes(page)
            files = await ft.FilePicker().pick_files(
                allow_multiple=False,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["pdf","xls","xlsx","doc","docx","png","jpg","jpeg"],
                with_data=use_data,
            )
            if files:
                selected = files[0]
                picked["name"] = selected.name
                if use_data:
                    picked["path"] = None
                    picked["data"] = selected.bytes
                    if not picked["data"]:
                        picked["data"] = picked["name"] = None
                        file_t.value = "Could not read file (try a smaller file or another browser)."
                        page.update()
                        return
                else:
                    picked["path"] = selected.path
                    picked["data"] = None
                    if not picked["path"] or not os.path.isfile(picked["path"]):
                        picked["path"] = picked["data"] = picked["name"] = None
                        file_t.value = "Could not access that file path."
                        page.update()
                        return
                file_t.value = f"Selected: {selected.name}"
                if not (f_title.value or "").strip():
                    f_title.value = os.path.splitext(selected.name)[0]
            else:
                picked["path"] = picked["data"] = picked["name"] = None
                file_t.value = "No file selected."
            page.update()

        async def _do_save():
            doc = pending_download["doc"]
            pending_download["doc"] = None
            if not doc:
                return
            try:
                ok_dl = await save_file_to_user(
                    page,
                    dialog_title="Save Document",
                    file_name=doc.file_name,
                    disk_source_path=doc.stored_path,
                )
                if ok_dl:
                    ok_t.value = "Document downloaded."
                    err_t.value = ""
                    page.update()
            except Exception as ex:
                err_t.value = str(ex)
                ok_t.value = ""
                page.update()

        def pick_file(_):
            page.run_task(_do_pick)

        def upload(_):
            err_t.value = ok_t.value = ""
            path, data, name = picked["path"], picked["data"], picked["name"]
            session_id, token = picked.get("session_id"), picked.get("token")
            has_path = path and os.path.isfile(path)
            has_bytes = data and name
            has_session = session_id and token
            if not has_path and not has_bytes and not has_session:
                err_t.value = "Select a file to upload."
                page.update()
                return
            try:
                if has_session:
                    svc.save_document_from_session(
                        session_id,
                        token=token,
                        title=f_title.value or "",
                        agenda=agenda_dd.value or "Other",
                        notes=f_notes.value or "",
                        created_by=current_user.id if current_user else None,
                    )
                elif has_bytes:
                    svc.save_document_from_bytes(
                        data,
                        name,
                        f_title.value or "",
                        agenda_dd.value or "Other",
                        f_notes.value or "",
                        created_by=current_user.id if current_user else None,
                    )
                else:
                    svc.save_document(
                        path,
                        f_title.value or "",
                        agenda_dd.value or "Other",
                        f_notes.value or "",
                        created_by=current_user.id if current_user else None,
                    )
                ok_t.value = "Document uploaded successfully."
                picked["path"] = picked["data"] = picked["name"] = None
                picked["session_id"] = picked["token"] = None
                f_title.value = ""
                f_notes.value = ""
                agenda_dd.value = "Bank Slips"
                file_t.value = "No file selected."
                refresh()
                page.update()
            except ValueError as e:
                err_t.value = str(e)
                page.update()

        filter_dd.on_select = lambda e: (refresh(), page.update())
        refresh()
        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Upload Documents", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Upload bank slips, Excel sheets, Word files, PDFs, or images and organize them by agenda.",
                        color=P("muted"), size=12),
                    ft.Row([f_title, agenda_dd], spacing=10),
                    f_notes,
                    ft.Row([
                        btn_primary("Choose File",
                                    icon=ft.Icons.UPLOAD_FILE_OUTLINED,
                                    on_click=pick_file,
                                    color=BLUE),
                        btn_primary("Direct to Storage",
                                    icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                                    visible=direct_upload_enabled(page),
                                    on_click=lambda _: page.run_task(_open_direct),
                                    color=BLUE),
                        btn_primary("Upload Document",
                                    icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                                    on_click=upload,
                                    color=PRIMARY),
                    ], spacing=10),
                    file_t,
                    allowed_t,
                    ft.Row([err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=16,
            ),
            divider(),
            ft.Row([
                ft.Text("Document Archive", color=P("text"), size=13,
                        weight=ft.FontWeight.W_600),
                filter_dd,
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            list_col,
        ]

    # ── Bank Accounts ─────────────────────────────────────────────────────────
    def show_bank():
        content.controls.clear()
        f_acname = field("Account Name", "e.g. Main Workspace Account")
        f_bank   = field("Bank Name", "e.g. CRDB Bank")
        f_acno   = field("Account Number", "e.g. 0123456789")
        f_curr   = themed_dropdown(
            label="Currency",
            options=[ft.DropdownOption(c) for c in
                     ["USD","TZS","KES","UGX","EUR","GBP"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=130,
        )
        f_bal = field("Opening Balance", "0.00",
                       keyboard=ft.KeyboardType.NUMBER,
                       expand=False, width=150)

        def add_bank(_):
            err_t.value = ok_t.value = ""
            name = f_acname.value or ""
            bank = f_bank.value or ""
            acno = f_acno.value or ""
            curr = f_curr.value or "USD"
            try:
                bal = float(f_bal.value or 0)
            except ValueError:
                err_t.value = "Invalid balance."; page.update(); return
            if not name or not bank or not acno:
                err_t.value = "All fields required."; page.update(); return
            svc.add_bank_account(name, bank, acno, curr, bal)
            ok_t.value = f"✓ Bank account '{name}' added."
            show_bank(); page.update()

        banks = svc.get_bank_accounts()
        bank_opts = [ft.DropdownOption(
            key=str(b.id), text=f"{b.name} ({b.bank_name})") for b in banks]
        tx_bank_dd = themed_dropdown(
            label="Bank Account",
            options=bank_opts,
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=True,
            value=str(banks[0].id) if len(banks) == 1 else None,
        )
        f_tx_date = date_field(page, "Date", str(date.today()),
                               expand=False, width=140)
        f_tx_desc = field("Description", "e.g. Cash deposit")
        f_tx_amount = field("Amount", "0.00",
                            keyboard=ft.KeyboardType.NUMBER,
                            expand=False, width=140)
        tx_type_dd = themed_dropdown(
            label="Type",
            options=[ft.DropdownOption("credit"), ft.DropdownOption("debit")],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=130,
        )

        def add_tx(_):
            err_t.value = ok_t.value = ""
            if not tx_bank_dd.value:
                err_t.value = "Select a bank account first."
                page.update(); return
            desc = f_tx_desc.value or ""
            tx_type = tx_type_dd.value or ""
            if not desc or not tx_type:
                err_t.value = "Description and type required."
                page.update(); return
            try:
                tx_date = date.fromisoformat(f_tx_date.value)
                amount = float(f_tx_amount.value or 0)
            except ValueError:
                err_t.value = "Invalid date or amount."
                page.update(); return
            if amount <= 0:
                err_t.value = "Amount must be greater than zero."
                page.update(); return
            try:
                svc.add_bank_transaction(
                    int(tx_bank_dd.value), tx_date, desc, amount, tx_type)
                ok_t.value = "✓ Bank transaction added."
                f_tx_desc.value = ""
                f_tx_amount.value = ""
                tx_type_dd.value = None
                show_bank(); page.update()
            except ValueError as e:
                err_t.value = str(e)
                page.update()

        list_col = ft.Column(spacing=8)
        for b in banks:
            txns = svc.get_transactions(b.id)

            def reconcile_fn(txid):
                def fn(_):
                    svc.reconcile(txid)
                    ok_t.value = "Transaction reconciled."
                    err_t.value = ""
                    show_bank(); page.update()
                return fn

            list_col.controls.append(ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Column([
                            ft.Text(b.name, color=P("text"), size=14,
                                    weight=ft.FontWeight.BOLD),
                            ft.Text(f"{b.bank_name} • {b.account_no}",
                                    color=P("muted"), size=12),
                        ], expand=True),
                        ft.Column([
                            ft.Text(f"{b.currency} {b.balance:,.2f}",
                                    color=GREEN if b.balance >= 0 else RED,
                                    size=18, weight=ft.FontWeight.BOLD),
                            ft.Text(f"{len(txns)} transactions",
                                    color=P("muted"), size=11),
                        ], horizontal_alignment=ft.CrossAxisAlignment.END),
                    ]),
                    ft.Divider(color=P("border")),
                    ft.Text("Recent Transactions", color=P("muted"),
                            size=11, weight=ft.FontWeight.W_500),
                    *([
                        ft.Row([
                            ft.Text(str(t.date), color=P("muted"),
                                    size=11, width=100),
                            ft.Text(t.description, color=P("text"),
                                    size=12, expand=True),
                            ft.Text(
                                f"{'+'if t.type=='credit' else '-'}"
                                f"{currency}{t.amount:,.2f}",
                                color=GREEN if t.type=="credit" else RED,
                                size=12, weight=ft.FontWeight.W_500),
                            status_badge(
                                "Reconciled" if t.is_reconciled else "Open",
                                color=GREEN if t.is_reconciled else AMBER),
                            ft.IconButton(
                                ft.Icons.DONE_ALL_OUTLINED,
                                icon_color=BLUE, icon_size=16,
                                tooltip="Mark reconciled",
                                visible=not t.is_reconciled,
                                on_click=reconcile_fn(t.id),
                            ),
                        ], spacing=8)
                        for t in txns[:5]
                    ] or [
                        ft.Text("No transactions yet.",
                                color=P("muted"), size=12)
                    ]),
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=16, padding=ft.Padding.all(16)))

        content.controls.append(panel(
            ft.Column([
                ft.Text("Add Bank Account", color=P("text"), size=13,
                        weight=ft.FontWeight.W_600),
                ft.Row([f_acname, f_bank, f_acno, f_curr, f_bal],
                       spacing=10),
                ft.Row([btn_primary("Add Account", icon=ft.Icons.ADD,
                                     on_click=add_bank, color=BLUE),
                        err_t, ok_t], spacing=10),
            ], spacing=10),
            padding=14))
        content.controls.append(divider())
        content.controls.append(panel(
            ft.Column([
                ft.Text("Add Bank Transaction", color=P("text"), size=13,
                        weight=ft.FontWeight.W_600),
                ft.Text(
                    "Record deposits and withdrawals, then reconcile them after review.",
                    color=P("muted"), size=12),
                ft.Row([tx_bank_dd, f_tx_date, tx_type_dd, f_tx_amount],
                       spacing=10),
                f_tx_desc,
                ft.Row([btn_primary("Record Transaction",
                                     icon=ft.Icons.SYNC_ALT_OUTLINED,
                                     on_click=add_tx, color=PRIMARY),
                        err_t, ok_t], spacing=10),
            ], spacing=10),
            padding=14))
        content.controls.append(divider())
        content.controls.append(list_col)

    # ── Budgets ───────────────────────────────────────────────────────────────
    def show_budgets():
        content.controls.clear()
        f_bname = field("Budget Name", "e.g. Q1 Marketing Budget")
        f_amt   = field("Amount", "0.00",
                         keyboard=ft.KeyboardType.NUMBER,
                         expand=False, width=150)
        f_per   = themed_dropdown(
            label="Period",
            options=[ft.DropdownOption(p) for p in
                     ["monthly","quarterly","yearly"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=150,
        )
        f_cat   = themed_dropdown(
            label="Category",
            options=[ft.DropdownOption(c) for c in
                     ["Rent","Utilities","Salaries","Supplies",
                      "Marketing","Transport","Other"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=True,
        )
        f_start = date_field(page, "Start Date", str(date.today()),
                             expand=False, width=140)
        f_end   = date_field(page, "End Date", str(date.today()),
                             expand=False, width=140)

        def add_budget(_):
            err_t.value = ok_t.value = ""
            name = f_bname.value or ""
            cat  = f_cat.value or ""
            per  = f_per.value or ""
            try:
                amt   = float(f_amt.value or 0)
                start = date.fromisoformat(f_start.value)
                end   = date.fromisoformat(f_end.value)
            except ValueError:
                err_t.value = "Invalid amount or dates."; page.update(); return
            if not name or not per:
                err_t.value = "Name and period required."; page.update(); return
            svc.add_budget(name, amt, per, start, end, cat)
            ok_t.value = f"✓ Budget '{name}' created."
            show_budgets(); page.update()

        budgets = svc.get_budgets()
        list_col = ft.Column(spacing=6)
        for b in budgets:
            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(b.name, color=P("text"), size=13,
                                weight=ft.FontWeight.W_500, expand=True),
                        ft.Text(f"{b.period} • {b.category or 'All'}",
                                color=P("muted"), size=11),
                    ], expand=True),
                    ft.Text(f"{currency}{b.amount:,.2f}",
                            color=GREEN, size=14,
                            weight=ft.FontWeight.BOLD),
                    ft.Text(f"{b.start_date} → {b.end_date}",
                            color=P("muted"), size=11),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE,
                                   icon_color=RED, icon_size=16,
                                   on_click=lambda e, bid=b.id: (
                                       svc.delete_budget(bid),
                                       show_budgets(),
                                       page.update())),
                ], spacing=10),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        content.controls.append(panel(
            ft.Column([
                ft.Text("Add Budget", color=P("text"), size=13,
                        weight=ft.FontWeight.W_600),
                ft.Row([f_bname, f_amt, f_per, f_cat], spacing=10),
                ft.Row([f_start, f_end], spacing=10),
                ft.Row([btn_primary("Create Budget", icon=ft.Icons.ADD,
                                     on_click=add_budget, color=PRIMARY),
                        err_t, ok_t], spacing=10),
            ], spacing=10),
            padding=14))
        content.controls.append(divider())
        content.controls.append(list_col)

    # ── Assets ────────────────────────────────────────────────────────────────
    def show_assets():
        content.controls.clear()
        f_aname = field("Asset Name", "e.g. Company Vehicle")
        f_atype = field("Asset Type", "e.g. Vehicle")
        f_price = field("Purchase Price", "0.00",
                         keyboard=ft.KeyboardType.NUMBER,
                         expand=False, width=150)
        f_salv  = field("Salvage Value", "0.00",
                         keyboard=ft.KeyboardType.NUMBER,
                         expand=False, width=130)
        f_life  = field("Useful Life (yrs)", "5",
                         keyboard=ft.KeyboardType.NUMBER,
                         expand=False, width=130)
        f_pdate = date_field(page, "Purchase Date", str(date.today()),
                             expand=False, width=140)

        def add_asset(_):
            err_t.value = ok_t.value = ""
            name  = f_aname.value or ""
            atype = f_atype.value or ""
            try:
                price = float(f_price.value or 0)
                salv  = float(f_salv.value  or 0)
                life  = int(f_life.value    or 5)
                pdate = date.fromisoformat(f_pdate.value)
            except ValueError:
                err_t.value = "Invalid numbers or date."; page.update(); return
            if not name or not atype:
                err_t.value = "Name and type required."; page.update(); return
            svc.add_asset(name, atype, pdate, price, salv, life)
            ok_t.value = f"✓ Asset '{name}' added."
            show_assets(); page.update()

        assets = svc.get_assets()
        list_col = ft.Column(spacing=6)
        for a in assets:
            book_val = round(a.purchase_price - a.salvage_value, 2)
            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(a.name, color=P("text"), size=13,
                                weight=ft.FontWeight.W_500),
                        ft.Text(f"{a.asset_type} • {a.purchase_date}",
                                color=P("muted"), size=11),
                    ], expand=3),
                    ft.Text(f"{currency}{a.purchase_price:,.2f}",
                            color=P("text"), size=13, expand=2),
                    ft.Text(f"Depr/yr: {currency}{a.annual_depreciation:,.2f}",
                            color=AMBER, size=12, expand=2),
                    ft.Text(f"Book: {currency}{book_val:,.2f}",
                            color=GREEN, size=13,
                            weight=ft.FontWeight.W_500, expand=2),
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        content.controls.append(panel(
            ft.Column([
                ft.Text("Add Asset", color=P("text"), size=13,
                        weight=ft.FontWeight.W_600),
                ft.Row([f_aname, f_atype, f_price, f_salv, f_life, f_pdate],
                       spacing=10),
                ft.Row([btn_primary("Add Asset", icon=ft.Icons.ADD,
                                     on_click=add_asset, color=AMBER),
                        err_t, ok_t], spacing=10),
            ], spacing=10),
            padding=14))
        content.controls.append(divider())
        content.controls.append(list_col)

    # ── Reports ───────────────────────────────────────────────────────────────
    def show_reports():
        content.controls.clear()
        pl, reports_pl_from_ops = _canonical_pl()
        bs = svc.balance_sheet()
        active_staff = len(hr_svc.get_employees("active")) if hr_svc else 0
        payroll_required = (
            round(sum(float(getattr(e, "salary", 0.0) or 0.0) for e in (hr_svc.get_employees("active") if hr_svc else [])), 2)
            if hr_svc else 0.0
        )
        month_label = date.today().strftime("%Y-%m")
        base_margin_ratio = (float(pl["net"]) / float(pl["revenue"])) if float(pl["revenue"] or 0) > 0 else 0.0
        req_exp_field = field(
            "Required Monthly Expenses",
            f"{float(pl['expenses'] or 0.0):.2f}",
            keyboard=ft.KeyboardType.NUMBER,
            expand=True,
        )
        buffer_field = field(
            "Safety Buffer %",
            "0",
            keyboard=ft.KeyboardType.NUMBER,
            expand=False,
            width=170,
        )
        pred_line_1 = ft.Text("", color=P("muted"), size=11)
        pred_line_2 = ft.Text("", color=P("muted"), size=11)

        def _recalc_predictor():
            try:
                req_exp = max(0.0, float(req_exp_field.value or 0.0))
            except Exception:
                req_exp = float(pl["expenses"] or 0.0)
            try:
                buf = max(0.0, float(buffer_field.value or 0.0))
            except Exception:
                buf = 0.0
            req_profit = round(payroll_required + req_exp, 2)
            req_profit_buf = round(req_profit * (1.0 + (buf / 100.0)), 2)
            pred_line_1.value = (
                f"Required profit ({month_label}): {currency}{req_profit:,.2f} "
                f"-> with {buf:.1f}% buffer: {currency}{req_profit_buf:,.2f}"
            )
            if base_margin_ratio > 0:
                req_rev = round(req_profit_buf / base_margin_ratio, 2)
                pred_line_2.value = (
                    f"Estimated revenue needed (using historical contribution margin): {currency}{req_rev:,.2f}"
                )
            else:
                pred_line_2.value = (
                    "Estimated revenue needed unavailable until contribution margin history is positive."
                )

        def _on_pred_change(e):
            _recalc_predictor()
            e.page.update()

        req_exp_field.on_change = _on_pred_change
        buffer_field.on_change = _on_pred_change
        _recalc_predictor()

        def _row(label, value, color=None):
            c = color or P("text")
            return ft.Container(
                content=ft.Row([
                    ft.Text(label, color=P("text"), size=13, expand=True),
                    ft.Text(f"{currency}{value:,.2f}", color=c,
                            size=13, weight=ft.FontWeight.BOLD),
                ]),
                padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                border=ft.border.only(
                    bottom=ft.BorderSide(1, P("border"))))

        content.controls += [
            ft.Row(
                [
                panel(
                    ft.Column([
                        ft.Text("Profit & Loss", color=P("text"),
                                size=16, weight=ft.FontWeight.W_600),
                        ft.Text("Income Statement (Operational)",
                                color=P("muted"), size=12),
                        *(
                            [
                                ft.Text(
                                    "Totals from Finance (sales contribution profit and expenses); GL revenue/expense balances are still zero.",
                                    color=P("muted"),
                                    size=10,
                                ),
                            ]
                            if reports_pl_from_ops
                            else []
                        ),
                        divider(),
                        _row("Total Revenue",  pl["revenue"],  GREEN),
                        _row("Total Expenses", pl["expenses"], RED),
                        ft.Container(
                            content=ft.Row([
                                ft.Text("NET AFTER RECORDED EXPENSES",
                                        color=P("text"), size=14,
                                        weight=ft.FontWeight.W_600,
                                        expand=True),
                                ft.Text(f"{currency}{pl['net']:,.2f}",
                                        color=GREEN if pl["net"]>=0 else RED,
                                        size=16, weight=ft.FontWeight.W_600),
                            ]),
                            padding=ft.Padding.all(14),
                            bgcolor=P("accent"),
                            border_radius=8),
                    ], spacing=8),
                    padding=18, expand=True),
                panel(
                    ft.Column([
                        ft.Text("Balance Sheet",
                                color=P("text"), size=16,
                                weight=ft.FontWeight.W_600),
                        ft.Text("Financial Position",
                                color=P("muted"), size=12),
                        divider(),
                        _row("Total Assets",      bs["assets"],      GREEN),
                        _row("Total Liabilities", bs["liabilities"], RED),
                        _row("Total Equity",      bs["equity"],      BLUE),
                        ft.Container(
                            content=ft.Row([
                                ft.Text("ASSETS = LIAB + EQUITY",
                                        color=P("muted"), size=11,
                                        expand=True),
                                ft.Text(
                                    "✓ Balanced" if abs(
                                        bs["assets"] -
                                        bs["liabilities"] -
                                        bs["equity"]) < 1
                                    else "⚠ Check entries",
                                    color=GREEN, size=12,
                                    weight=ft.FontWeight.W_600),
                            ]),
                            padding=ft.Padding.all(10),
                            bgcolor=P("accent"), border_radius=8),
                    ], spacing=8),
                    padding=18, expand=True),
                ],
                spacing=14,
                wrap=False,
                scroll=ft.ScrollMode.AUTO,
                vertical_alignment=ft.CrossAxisAlignment.START,
                alignment=ft.MainAxisAlignment.START,
            ),
            divider(),
            panel(
                ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text("Required Profit Predictor", color=P("text"), size=15, weight=ft.FontWeight.W_600),
                                ft.Text(f"Month: {month_label}", color=P("muted"), size=11),
                            ],
                            spacing=8,
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                        ft.Text(
                            "Predicts required profit after salaries and required monthly expenses.",
                            color=P("muted"),
                            size=11,
                        ),
                        ft.Row(
                            [
                                ft.Text(f"Active Staff: {active_staff}", color=P("text"), size=11),
                                ft.Text(f"Salary Obligation: {currency}{payroll_required:,.2f}", color=RED, size=11),
                            ],
                            spacing=8,
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                        ft.Row([req_exp_field, buffer_field], spacing=10),
                        pred_line_1,
                        pred_line_2,
                    ],
                    spacing=8,
                ),
                padding=18,
            ),
        ]

        # Department-scoped report export for the logged-in user.
        if auth and hr_svc:
            current_user = auth.current_user
            is_admin = bool(current_user and getattr(current_user, "role", "") == "admin")
            allowed_modules = set(getattr(current_user, "allowed_modules", []) or [])
            my_emp = hr_svc.get_employee_by_user(
                user_id=getattr(current_user, "id", None),
                email=getattr(current_user, "email", None),
            ) if current_user else None
            my_dept_id = getattr(my_emp, "department_id", None) if my_emp else None
            all_depts = hr_svc.get_departments() or []
            dept_map = {d.id: d.name for d in all_depts}
            my_dept_name = dept_map.get(my_dept_id, "Unassigned Department") if my_dept_id else "Unassigned Department"
            selected_dept = {"value": "all" if is_admin else (str(my_dept_id) if my_dept_id else "unassigned")}

            def _dept_label(dept_key: str) -> str:
                k = str(dept_key or "all")
                if k == "all":
                    return "All Departments"
                if k == "unassigned":
                    return "Unassigned Department"
                return str(dept_map.get(int(k), "Department")) if k.isdigit() else "Department"

            def _normalize_dept_scope(raw: str | None) -> str:
                if not is_admin:
                    return str(my_dept_id) if my_dept_id else "unassigned"
                v = str(raw or "all")
                allowed_scope = {"all"} | {str(d.id) for d in all_depts}
                return v if v in allowed_scope else "all"
            user_name_map = {}
            if user_svc:
                try:
                    user_name_map = {u.id: getattr(u, "full_name", f"User #{u.id}") for u in (user_svc.get_all_users() or [])}
                except Exception:
                    user_name_map = {}

            # Accounts export should contain accounting/finance records only.
            dept_categories: list[tuple[str, str]] = [
                ("overview", "Accounts Overview"),
                ("expenses", "Expenses"),
                ("invoices", "Invoices"),
                ("journal", "Journal Entries"),
                ("bills", "Bills (Payables)"),
                ("budgets", "Budgets"),
            ]
            seen_cat: set[str] = set()
            dept_categories = [
                (k, v) for k, v in dept_categories
                if (k not in seen_cat and not seen_cat.add(k))
            ]
            dept_category_map = {k: v for k, v in dept_categories}

            dept_cat_dd = themed_dropdown(
                label="Department report category",
                value="overview",
                options=[
                    ft.DropdownOption(key=k, text=v) for k, v in dept_categories
                ],
                width=230,
                dense=True,
            )
            dept_fmt_dd = themed_dropdown(
                label="Format",
                value="excel",
                options=[
                    ft.DropdownOption(key="word", text="Word (.docx)"),
                    ft.DropdownOption(key="excel", text="Excel (.xlsx)"),
                    ft.DropdownOption(key="powerpoint", text="PowerPoint (.pptx)"),
                    ft.DropdownOption(key="csv", text="CSV (.csv)"),
                    ft.DropdownOption(key="json", text="JSON (.json)"),
                ],
                width=190,
                dense=True,
            )
            dept_range_dd = themed_dropdown(
                label="Date range",
                value="30d",
                options=[
                    ft.DropdownOption(key="today", text="Today"),
                    ft.DropdownOption(key="7d", text="Last 7 days"),
                    ft.DropdownOption(key="30d", text="Last 30 days"),
                    ft.DropdownOption(key="all", text="All time"),
                ],
                width=180,
                dense=True,
            )
            dept_scope_dd = themed_dropdown(
                label="Department scope",
                value=selected_dept["value"],
                options=(
                    [ft.DropdownOption(key="all", text="All Departments")]
                    + [ft.DropdownOption(key=str(d.id), text=str(d.name or f"Department #{d.id}")) for d in all_depts]
                ) if is_admin else [
                    ft.DropdownOption(key=selected_dept["value"], text=_dept_label(selected_dept["value"]))
                ],
                width=230,
                dense=True,
            )
            dept_scope_dd.disabled = not is_admin
            dept_preset_name = field("Preset name", "e.g. Weekly Claims Review", expand=False, width=240)
            dept_preset_dd = themed_dropdown(label="Saved presets", options=[], width=260, dense=True)
            dept_info_t = ft.Text(
                (
                    "Admin scope enabled: generate reports for all departments or a selected department."
                    if is_admin else (
                        f"Generating from your department: {my_dept_name}."
                        if my_dept_id
                        else "No department linked to your profile. Ask HR to link your employee record."
                    )
                ),
                color=P("muted"),
                size=11,
            )
            dept_err_t = ft.Text("", color=RED, size=12)
            dept_ok_t = ft.Text("", color=GREEN, size=12)
            range_label_map = {"today": "Today", "7d": "Last 7 days", "30d": "Last 30 days", "all": "All time"}
            dept_preview_col = ft.Column(spacing=6, tight=True)
            dept_preview_state = {"rows": 10, "show_grid": False}
            rpt_oid = auth.organization_id if auth else 0

            def _dept_preset_path() -> str:
                os.makedirs("uploads", exist_ok=True)
                return os.path.join("uploads", f"dept_report_presets_org_{rpt_oid}.json")

            def _load_dept_presets() -> list[dict]:
                p = _dept_preset_path()
                if not os.path.exists(p):
                    return []
                try:
                    import json
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.load(f) or []
                    return data if isinstance(data, list) else []
                except Exception:
                    return []

            def _save_dept_presets(items: list[dict]) -> None:
                import json
                with open(_dept_preset_path(), "w", encoding="utf-8") as f:
                    json.dump(items, f, indent=2)

            def _refresh_dept_presets_dd():
                items = _load_dept_presets()
                dept_preset_dd.options = [
                    ft.DropdownOption(key=str(p.get("id")), text=str(p.get("name", f"Preset #{p.get('id')}")))
                    for p in items
                ]
                if dept_preset_dd.options and not dept_preset_dd.value:
                    dept_preset_dd.value = dept_preset_dd.options[0].key

            def _within_range(dt_obj) -> bool:
                if not dt_obj:
                    return False
                key = (dept_range_dd.value or "30d").strip().lower()
                try:
                    d = dt_obj.date() if hasattr(dt_obj, "date") else dt_obj
                except Exception:
                    return False
                today_d = date.today()
                if key == "all":
                    return True
                if key == "today":
                    return d == today_d
                if key == "7d":
                    return d >= (today_d - date.resolution * 7)
                return d >= (today_d - date.resolution * 30)

            def _summary_stats(rows: list[list[str]]) -> dict:
                stats = {
                    "records": max(0, len(rows) - 1),
                    "expense_total": 0.0,
                    "expense_count": 0,
                    "invoice_count": 0,
                    "invoice_total": 0.0,
                    "journal_count": 0,
                    "bills_count": 0,
                    "bills_total": 0.0,
                    "budget_count": 0,
                }
                for r in rows[1:]:
                    section = str(r[0] or "").strip().lower()
                    details = str(r[5] or "")
                    if section == "expense":
                        stats["expense_count"] += 1
                        try:
                            amt_txt = details.split("|")[-1].strip().replace(currency, "").replace(",", "")
                            stats["expense_total"] += float(amt_txt or 0.0)
                        except Exception:
                            pass
                    elif section == "invoice":
                        stats["invoice_count"] += 1
                        try:
                            amt_txt = details.split("|")[-1].strip().replace(currency, "").replace(",", "")
                            stats["invoice_total"] += float(amt_txt or 0.0)
                        except Exception:
                            pass
                    elif section == "journal":
                        stats["journal_count"] += 1
                    elif section == "bill":
                        stats["bills_count"] += 1
                        try:
                            amt_txt = details.split("|")[-1].strip().replace(currency, "").replace(",", "")
                            stats["bills_total"] += float(amt_txt or 0.0)
                        except Exception:
                            pass
                    elif section == "budget":
                        stats["budget_count"] += 1
                return stats

            def _dept_analytics_rows(category: str) -> list[dict]:
                scope_key = str(selected_dept["value"] or "all")
                if scope_key == "all":
                    employees = hr_svc.get_employees(status=None) or []
                elif scope_key == "unassigned":
                    employees = []
                elif scope_key.isdigit():
                    employees = [
                        e for e in (hr_svc.get_employees(status=None) or [])
                        if getattr(e, "department_id", None) == int(scope_key)
                    ]
                else:
                    employees = []
                if not employees:
                    return []
                dept_user_ids = {getattr(e, "user_id", None) for e in employees if getattr(e, "user_id", None) is not None}
                def _actor_name(uid) -> str:
                    if uid is None:
                        return "Unknown"
                    return str(user_name_map.get(uid, f"User #{uid}"))

                if category not in dept_category_map:
                    category = "overview"
                dept_name = _dept_label(selected_dept["value"])
                dept_id = int(scope_key) if scope_key.isdigit() else None
                profile = getattr(auth, "current_profile", None)
                currency_code = str(getattr(profile, "currency", "") or "").strip()
                analytics_rows: list[dict] = []

                if category in ("overview", "expenses"):
                    with get_session() as db:
                        expense_rows = (
                            db.query(ExpenseRow)
                            .filter_by(organization_id=rpt_oid)
                            .order_by(ExpenseRow.created_at.desc())
                            .all()
                        )
                    for ex in expense_rows:
                        created_by = getattr(ex, "created_by", None)
                        if created_by not in dept_user_ids:
                            continue
                        created_at = getattr(ex, "created_at", None)
                        if created_at and not _within_range(created_at):
                            continue
                        analytics_rows.append(
                            canonical_report_row(
                                report_family="accounts",
                                report_type=category,
                                report_name="Department Report",
                                workspace_id=rpt_oid,
                                workspace_name=str(getattr(profile, "business_name", "") or ""),
                                department_id=dept_id,
                                department_name=dept_name,
                                source_module="accounts",
                                record_type="expense",
                                record_id=getattr(ex, "id", None),
                                event_timestamp=created_at,
                                actor_user_id=created_by,
                                actor_name=_actor_name(created_by),
                                status="posted",
                                category=str(getattr(ex, "category", "") or "Expense"),
                                currency=currency_code,
                                amount=float(getattr(ex, "amount", 0.0) or 0.0),
                                notes=str(getattr(ex, "title", "") or ""),
                            )
                        )

                if category in ("overview", "invoices"):
                    invoices = inv_svc.get_all() if inv_svc else []
                    for inv in invoices:
                        created_by = getattr(inv, "created_by", None)
                        if created_by not in dept_user_ids:
                            continue
                        created_at = getattr(inv, "created_at", None)
                        if created_at and not _within_range(created_at):
                            continue
                        analytics_rows.append(
                            canonical_report_row(
                                report_family="accounts",
                                report_type=category,
                                report_name="Department Report",
                                workspace_id=rpt_oid,
                                workspace_name=str(getattr(profile, "business_name", "") or ""),
                                department_id=dept_id,
                                department_name=dept_name,
                                source_module="accounts",
                                record_type="invoice",
                                record_id=getattr(inv, "id", None),
                                reference=getattr(inv, "invoice_number", "") or "N/A",
                                event_timestamp=created_at,
                                due_date=getattr(inv, "due_date", None),
                                actor_user_id=created_by,
                                actor_name=_actor_name(created_by),
                                status=str(getattr(inv, "status", "") or "draft"),
                                currency=currency_code,
                                amount=float(getattr(inv, "total", 0.0) or 0.0),
                                customer_name=str(getattr(inv, "customer_name", "") or ""),
                                notes=str(getattr(inv, "notes", "") or ""),
                            )
                        )

                if category in ("overview", "journal"):
                    for je in (svc.get_journal_entries() or []):
                        if getattr(je, "created_by", None) not in dept_user_ids:
                            continue
                        created_at = getattr(je, "created_at", None)
                        if created_at and not _within_range(created_at):
                            continue
                        analytics_rows.append(
                            canonical_report_row(
                                report_family="accounts",
                                report_type=category,
                                report_name="Department Report",
                                workspace_id=rpt_oid,
                                workspace_name=str(getattr(profile, "business_name", "") or ""),
                                department_id=dept_id,
                                department_name=dept_name,
                                source_module="accounts",
                                record_type="journal",
                                record_id=getattr(je, "id", None),
                                reference=getattr(je, "reference", "") or "",
                                event_timestamp=created_at,
                                actor_user_id=getattr(je, "created_by", None),
                                actor_name=_actor_name(getattr(je, "created_by", None)),
                                status=str(getattr(je, "status", "") or "draft"),
                                currency=currency_code,
                                debit_total=float(getattr(je, "total_debit", 0.0) or 0.0),
                                credit_total=float(getattr(je, "total_credit", 0.0) or 0.0),
                                notes=str(getattr(je, "description", "") or ""),
                            )
                        )

                if category in ("overview", "bills"):
                    for b in (svc.get_bills() or []):
                        if getattr(b, "created_by", None) not in dept_user_ids:
                            continue
                        created_at = getattr(b, "created_at", None)
                        if created_at and not _within_range(created_at):
                            continue
                        analytics_rows.append(
                            canonical_report_row(
                                report_family="accounts",
                                report_type=category,
                                report_name="Department Report",
                                workspace_id=rpt_oid,
                                workspace_name=str(getattr(profile, "business_name", "") or ""),
                                department_id=dept_id,
                                department_name=dept_name,
                                source_module="accounts",
                                record_type="bill",
                                record_id=getattr(b, "id", None),
                                reference=getattr(b, "bill_number", "") or "",
                                event_timestamp=created_at,
                                due_date=getattr(b, "due_date", None),
                                actor_user_id=getattr(b, "created_by", None),
                                actor_name=_actor_name(getattr(b, "created_by", None)),
                                status=str(getattr(b, "status", "") or "unpaid"),
                                currency=currency_code,
                                amount=float(getattr(b, "amount", 0.0) or 0.0),
                                vendor_name=str(getattr(b, "vendor_name", "") or ""),
                                notes=str(getattr(b, "notes", "") or ""),
                            )
                        )

                if category in ("overview", "budgets"):
                    for bg in (svc.get_budgets() or []):
                        if getattr(bg, "created_by", None) not in dept_user_ids:
                            continue
                        created_at = getattr(bg, "created_at", None)
                        if created_at and not _within_range(created_at):
                            continue
                        analytics_rows.append(
                            canonical_report_row(
                                report_family="accounts",
                                report_type=category,
                                report_name="Department Report",
                                workspace_id=rpt_oid,
                                workspace_name=str(getattr(profile, "business_name", "") or ""),
                                department_id=dept_id,
                                department_name=dept_name,
                                source_module="accounts",
                                record_type="budget",
                                record_id=getattr(bg, "id", None),
                                event_timestamp=created_at,
                                actor_user_id=getattr(bg, "created_by", None),
                                actor_name=_actor_name(getattr(bg, "created_by", None)),
                                status="active",
                                currency=currency_code,
                                amount=float(getattr(bg, "amount", 0.0) or 0.0),
                                period_label=str(getattr(bg, "period", "") or "budget"),
                                notes=str(getattr(bg, "name", "") or ""),
                            )
                        )
                return analytics_rows

            def _dept_rows(category: str) -> list[list[str]]:
                rows = [["section", "timestamp", "type", "status", "actor", "details"]]
                for row in _dept_analytics_rows(category):
                    record_type = str(row.get("record_type", "") or "").strip().lower()
                    detail = ""
                    if record_type == "expense":
                        detail = f"{row.get('notes', '')} | {currency}{float(row.get('amount') or 0.0):,.2f}"
                    elif record_type == "invoice":
                        detail = f"{row.get('reference', '') or 'N/A'} | {row.get('customer_name', '')} | {currency}{float(row.get('amount') or 0.0):,.2f}"
                    elif record_type == "journal":
                        detail = f"{row.get('reference', '')} | Dr {currency}{float(row.get('debit_total') or 0.0):,.2f} | Cr {currency}{float(row.get('credit_total') or 0.0):,.2f}"
                    elif record_type == "bill":
                        detail = f"{row.get('reference', '')} | {row.get('vendor_name', '')} | {currency}{float(row.get('amount') or 0.0):,.2f}"
                    elif record_type == "budget":
                        detail = f"{row.get('notes', '')} | {currency}{float(row.get('amount') or 0.0):,.2f}"
                    rows.append([
                        record_type,
                        str(row.get("event_timestamp", "") or ""),
                        str(row.get("category", "") or row.get("period_label", "") or record_type.title()),
                        str(row.get("status", "") or ""),
                        str(row.get("actor_name", "") or ""),
                        detail,
                    ])
                return rows

            def _excel_col_name(idx: int) -> str:
                i = idx + 1
                out = ""
                while i > 0:
                    i, rem = divmod(i - 1, 26)
                    out = chr(65 + rem) + out
                return out

            _DEPT_PREVIEW_HEIGHT = 400
            _DEPT_PREVIEW_COL_CAP = 24

            def _dept_cell_txt(v) -> str:
                if v is None:
                    return ""
                if isinstance(v, float) and math.isnan(v):
                    return ""
                return str(v).replace("\n", " ").replace("\r", "")

            def _excel_preview(rows: list[list[str]]) -> ft.Control:
                try:
                    visible = [list(r) for r in rows[: (dept_preview_state["rows"] + 1)]]
                    if len(visible) <= 1:
                        return ft.Text("No records in selected report scope.", color=P("muted"), size=12)
                    col_count = max(len(r) for r in visible)
                    truncated = False
                    if col_count > _DEPT_PREVIEW_COL_CAP:
                        truncated = True
                        col_count = _DEPT_PREVIEW_COL_CAP
                    for r in visible:
                        if len(r) < col_count:
                            r.extend([""] * (col_count - len(r)))
                        elif len(r) > col_count:
                            del r[col_count:]
                    for r in visible:
                        for i, cell in enumerate(r):
                            r[i] = _dept_cell_txt(cell)

                    top_header = ft.Row(
                        [ft.Container(width=44)] + [
                            ft.Container(
                                width=145,
                                alignment=ft.Alignment.CENTER,
                                bgcolor=P("accent"),
                                border=ft.Border.all(1, P("border")),
                                padding=ft.Padding.symmetric(horizontal=6, vertical=6),
                                content=ft.Text(
                                    _excel_col_name(c),
                                    color=P("muted"),
                                    size=10,
                                    weight=ft.FontWeight.W_600,
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                    no_wrap=True,
                                ),
                            )
                            for c in range(col_count)
                        ],
                        spacing=0,
                    )
                    sheet_rows: list[ft.Control] = []
                    for ridx, row_vals in enumerate(visible):
                        cells = list(row_vals[:col_count])
                        while len(cells) < col_count:
                            cells.append("")
                        sheet_rows.append(
                            ft.Row(
                                controls=[
                                    ft.Container(
                                        width=44,
                                        alignment=ft.Alignment.CENTER,
                                        bgcolor=P("accent"),
                                        border=ft.Border.all(1, P("border")),
                                        padding=ft.Padding.symmetric(horizontal=4, vertical=6),
                                        content=ft.Text(
                                            str(ridx + 1),
                                            color=P("muted"),
                                            size=10,
                                            weight=ft.FontWeight.W_600,
                                            max_lines=1,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                            no_wrap=True,
                                        ),
                                    ),
                                    *[
                                        ft.Container(
                                            width=145,
                                            border=ft.Border.all(1, P("border")),
                                            bgcolor=P("card") if ridx == 0 else P("accent"),
                                            padding=ft.Padding.symmetric(horizontal=6, vertical=6),
                                            content=ft.Text(
                                                cells[c],
                                                color=P("text"),
                                                size=11,
                                                max_lines=1,
                                                overflow=ft.TextOverflow.ELLIPSIS,
                                                no_wrap=True,
                                            ),
                                        )
                                        for c in range(col_count)
                                    ],
                                ],
                                spacing=0,
                                tight=True,
                            )
                        )

                    pad_v = 16
                    hdr = 40
                    trunc_h = 22 if truncated else 0
                    gaps = 8 if truncated else 4
                    inner_avail = max(0, _DEPT_PREVIEW_HEIGHT - pad_v)
                    inner_h = max(96, inner_avail - hdr - trunc_h - gaps)
                    lv = ft.ListView(
                        controls=sheet_rows,
                        expand=True,
                        spacing=0,
                        padding=0,
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        build_controls_on_demand=False,
                    )
                    chrome: list[ft.Control] = [top_header]
                    if truncated:
                        chrome.append(
                            ft.Text(
                                f"Preview shows first {_DEPT_PREVIEW_COL_CAP} columns only.",
                                color=P("muted"),
                                size=10,
                                max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            )
                        )
                    chrome.append(
                        ft.Container(
                            height=inner_h,
                            clip_behavior=ft.ClipBehavior.HARD_EDGE,
                            content=lv,
                        )
                    )
                    return ft.Container(
                        height=_DEPT_PREVIEW_HEIGHT,
                        border=ft.Border.all(1, P("border")),
                        border_radius=8,
                        padding=ft.Padding.all(8),
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        content=ft.Column(chrome, spacing=4, tight=True),
                    )
                except Exception as ex:
                    traceback.print_exc()
                    return ft.Text(f"Preview Error: {ex}", color=RED, size=12)

            def _render_dept_preview():
                dept_preview_col.controls.clear()
                rows = _dept_rows((dept_cat_dd.value or "overview").strip().lower())
                fmt = (dept_fmt_dd.value or "excel").strip().lower()
                dept_preview_col.controls.append(
                    ft.Row(
                        [
                            ft.Text(f"Category: {dept_category_map.get((dept_cat_dd.value or 'overview'), 'Overview')}", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                            ft.Text(f"Department: {_dept_label(selected_dept['value'])}", color=P("muted"), size=11),
                        ],
                        spacing=8,
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    )
                )
                dept_preview_col.controls.append(
                    status_badge("Records", str(max(0, len(rows) - 1)), BLUE)
                )
                dept_preview_col.controls.append(divider())
                if not dept_preview_state.get("show_grid", False):
                    nrec = max(0, len(rows) - 1)
                    dept_preview_col.controls.append(
                        ft.Text(
                            f"{nrec} row(s) match current filters. Enable 'Show spreadsheet preview' below to see a sample grid, "
                            "or use Generate / Smoke Test / Print.",
                            color=P("muted"),
                            size=11,
                        )
                    )
                    return
                if fmt == "excel":
                    dept_preview_col.controls.append(_excel_preview(rows))
                elif fmt == "word":
                    if len(rows) <= 1:
                        dept_preview_col.controls.append(ft.Text("No records in selected report scope.", color=P("muted"), size=12))
                    else:
                        dept_preview_col.controls.append(ft.Text("Word preview", color=P("text"), size=12, weight=ft.FontWeight.W_600))
                        for r in rows[1 : dept_preview_state["rows"] + 1]:
                            dept_preview_col.controls.append(ft.Text(" | ".join(str(x) for x in r[1:]), color=P("text"), size=11))
                else:
                    if len(rows) <= 1:
                        dept_preview_col.controls.append(ft.Text("No records in selected report scope.", color=P("muted"), size=12))
                    else:
                        dept_preview_col.controls.append(ft.Text("PowerPoint preview", color=P("text"), size=12, weight=ft.FontWeight.W_600))
                        dept_preview_col.controls.append(ft.Text("Slide 1: Cover + filters", color=P("muted"), size=11))
                        dept_preview_col.controls.append(ft.Text("Slide 2: Highlights", color=P("muted"), size=11))
                        for r in rows[1 : min(len(rows), dept_preview_state["rows"] + 1)]:
                            dept_preview_col.controls.append(ft.Text(f"- {' | '.join(str(x) for x in r[1:4])}", color=P("text"), size=11))

            def _set_dept_preview_rows(key: str):
                try:
                    val = int(key)
                except Exception:
                    val = 10
                dept_preview_state["rows"] = val if val in (10, 25, 50) else 10
                _render_dept_preview()
                page.update()

            def _to_docx(rows: list[list[str]]) -> bytes:
                from docx import Document
                doc = Document()
                doc.add_heading("Department Business Report", level=1)
                stats = _summary_stats(rows)
                doc.add_paragraph(
                    f"Department: {_dept_label(selected_dept['value'])} | Category: {dept_cat_dd.value or 'overview'} | "
                    f"Range: {range_label_map.get((dept_range_dd.value or '30d').strip().lower(), 'Last 30 days')} | "
                    f"Generated: {format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)}) | "
                    f"Generated by: {getattr(current_user, 'full_name', 'Unknown')}"
                )
                doc.add_paragraph(
                    f"Summary -> Records: {stats['records']} | "
                    f"Expenses: {stats['expense_count']} ({currency}{stats['expense_total']:,.2f}) | "
                    f"Invoices: {stats['invoice_count']} ({currency}{stats['invoice_total']:,.2f}) | "
                    f"Journals: {stats['journal_count']} | Bills: {stats['bills_count']} ({currency}{stats['bills_total']:,.2f}) | "
                    f"Budgets: {stats['budget_count']}"
                )
                table = doc.add_table(rows=1, cols=6)
                table.style = "Light Grid Accent 1"
                for i, h in enumerate(rows[0]):
                    table.rows[0].cells[i].text = h.title()
                for r in rows[1:]:
                    cells = table.add_row().cells
                    for i, v in enumerate(r):
                        cells[i].text = str(v)
                bio = BytesIO()
                doc.save(bio)
                return bio.getvalue()

            def _to_xlsx(rows: list[list[str]]) -> bytes:
                from openpyxl import Workbook
                from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
                from openpyxl.utils import get_column_letter
                import re
                wb = Workbook()
                ws = wb.active
                ws.title = "Department Report"
                stats = _summary_stats(rows)
                total_cols = max(len(rows[0]) if rows else 1, 6)
                last_col = get_column_letter(total_cols)
                table_start = 12

                # Title and report context block.
                ws.merge_cells(f"A1:{last_col}1")
                ws["A1"] = "Department Business Report"
                ws["A1"].font = Font(bold=True, size=16, color="FFFFFF")
                ws["A1"].fill = PatternFill("solid", fgColor="1F4E78")
                ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
                ws.row_dimensions[1].height = 26

                meta = [
                    ("Department", _dept_label(selected_dept["value"])),
                    ("Category", dept_cat_dd.value or "overview"),
                    ("Date range", range_label_map.get((dept_range_dd.value or "30d").strip().lower(), "Last 30 days")),
                    ("Generated at", f"{format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)})"),
                    ("Generated by", getattr(current_user, "full_name", "Unknown")),
                ]
                for idx, (k, v) in enumerate(meta, start=3):
                    ws[f"A{idx}"] = k
                    ws[f"B{idx}"] = v
                    ws[f"A{idx}"].font = Font(bold=True, color="1F2937")
                    ws[f"A{idx}"].fill = PatternFill("solid", fgColor="EAF2FB")

                summary = [
                    ("Records", stats["records"]),
                    ("Expenses", stats["expense_count"]),
                    ("Expenses Total", stats["expense_total"]),
                    ("Invoices", stats["invoice_count"]),
                    ("Invoices Total", stats["invoice_total"]),
                    ("Journal Entries", stats["journal_count"]),
                    ("Bills", stats["bills_count"]),
                    ("Bills Total", stats["bills_total"]),
                    ("Budgets", stats["budget_count"]),
                ]
                ws["D3"] = "Executive Summary"
                ws["D3"].font = Font(bold=True, color="1F4E78")
                currency_labels = {"claims total", "expenses total", "invoices total", "bills total"}
                currency_fmt = f'"{str(currency or "").strip()}"#,##0.00' if str(currency or "").strip() else "#,##0.00"
                for idx, (k, v) in enumerate(summary, start=4):
                    ws[f"D{idx}"] = k
                    ws[f"E{idx}"] = v
                    ws[f"D{idx}"].font = Font(bold=True)
                    if str(k).strip().lower() in currency_labels:
                        ws[f"E{idx}"].number_format = currency_fmt

                for r_i, r in enumerate(rows, start=table_start):
                    ws.append(r)
                    if r_i == table_start:
                        for c in range(1, len(r) + 1):
                            cell = ws.cell(r_i, c)
                            cell.font = Font(bold=True, color="FFFFFF")
                            cell.fill = PatternFill("solid", fgColor="334155")
                            cell.alignment = Alignment(horizontal="center", vertical="center")
                    elif (r_i - table_start) % 2 == 1:
                        for c in range(1, len(r) + 1):
                            ws.cell(r_i, c).fill = PatternFill("solid", fgColor="F8FAFC")

                thin = Side(style="thin", color="D1D5DB")
                for row in ws.iter_rows(min_row=table_start, max_row=ws.max_row, min_col=1, max_col=total_cols):
                    for cell in row:
                        cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)

                headers = [str(h).strip().lower() for h in (rows[0] if rows else [])]
                numeric_hint = ("amount", "total", "value", "qty", "quantity", "count", "balance", "debit", "credit", "revenue", "expense", "net")
                date_hint = ("date", "time", "created", "updated", "posted", "due", "period")
                currency_hint = ("amount", "total", "value", "balance", "debit", "credit", "revenue", "expense", "net", "cost", "price", "salary", "payroll")
                currency_cols = {
                    idx for idx, h in enumerate(headers, start=1)
                    if any(k in h for k in currency_hint)
                }
                date_cols = {
                    idx for idx, h in enumerate(headers, start=1)
                    if any(k in h for k in date_hint)
                }

                def _to_number(v):
                    if isinstance(v, (int, float)):
                        return float(v)
                    if not isinstance(v, str):
                        return None
                    s = v.strip()
                    if not s:
                        return None
                    neg = s.startswith("(") and s.endswith(")")
                    s = s.strip("()")
                    cur = str(currency or "").strip()
                    if cur:
                        s = s.replace(cur, "")
                    s = s.replace(",", "").replace(" ", "")
                    s = re.sub(r"[^0-9.\-]", "", s)
                    if not s or s in {"-", ".", "-."}:
                        return None
                    try:
                        n = float(s)
                        return -n if neg else n
                    except Exception:
                        return None

                def _to_datetime(v):
                    if isinstance(v, datetime):
                        return v
                    if isinstance(v, date):
                        return v
                    if not isinstance(v, str):
                        return None
                    s = v.strip()
                    if not s:
                        return None
                    s = s.replace("T", " ")
                    for candidate in (s, s[:19], s[:16], s[:10]):
                        try:
                            if len(candidate) <= 10:
                                return date.fromisoformat(candidate)
                            return datetime.fromisoformat(candidate)
                        except Exception:
                            continue
                    return None

                for col_idx in date_cols:
                    for r_i in range(table_start + 1, ws.max_row + 1):
                        cell = ws.cell(r_i, col_idx)
                        dt = _to_datetime(cell.value)
                        if dt is None:
                            continue
                        cell.value = dt
                        if isinstance(dt, datetime):
                            cell.number_format = "yyyy-mm-dd hh:mm"
                        else:
                            cell.number_format = "yyyy-mm-dd"
                        cell.alignment = Alignment(horizontal="center", vertical="top")

                for col_idx, h in enumerate(headers, start=1):
                    if any(k in h for k in numeric_hint):
                        for r_i in range(table_start + 1, ws.max_row + 1):
                            cell = ws.cell(r_i, col_idx)
                            n = _to_number(cell.value)
                            if n is not None:
                                cell.value = n
                                if col_idx in currency_cols:
                                    cell.number_format = currency_fmt
                                elif abs(n - round(n)) < 1e-9:
                                    cell.number_format = "#,##0"
                                else:
                                    cell.number_format = "#,##0.00"
                            cell.alignment = Alignment(horizontal="right", vertical="top")

                numeric_cols = {
                    idx for idx, h in enumerate(headers, start=1)
                    if any(k in h for k in numeric_hint)
                }
                text_cols = set(range(1, total_cols + 1)) - numeric_cols - date_cols
                col_width: dict[int, float] = {}
                for c in range(1, total_cols + 1):
                    max_len = 10
                    for r_i in range(1, ws.max_row + 1):
                        v = ws.cell(r_i, c).value
                        if v is None:
                            continue
                        max_len = max(max_len, len(str(v)))
                    if c in date_cols:
                        width = 20
                    elif c in numeric_cols:
                        width = min(max(max_len + 2, 12), 18)
                    else:
                        width = min(max(max_len + 2, 14), 60)
                    col_width[c] = width
                    ws.column_dimensions[get_column_letter(c)].width = width

                # Elastic text wrapping and row heights so long detail fields remain visible.
                for r_i in range(table_start + 1, ws.max_row + 1):
                    max_lines = 1
                    for c in text_cols:
                        cell = ws.cell(r_i, c)
                        if cell.value is None:
                            continue
                        txt = str(cell.value)
                        width = max(int(col_width.get(c, 20)) - 2, 8)
                        lines = max(1, (len(txt) + width - 1) // width)
                        if lines > 1:
                            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
                        max_lines = max(max_lines, lines)
                    if max_lines > 1:
                        ws.row_dimensions[r_i].height = min(18 * max_lines, 140)

                ws.freeze_panes = f"A{table_start + 1}"
                if ws.max_row > table_start:
                    ws.auto_filter.ref = f"A{table_start}:{get_column_letter(len(rows[0]))}{ws.max_row}"
                bio = BytesIO()
                wb.save(bio)
                return bio.getvalue()

            def _to_pptx(rows: list[list[str]]) -> bytes:
                from pptx import Presentation
                from pptx.util import Inches, Pt
                prs = Presentation()
                stats = _summary_stats(rows)
                s1 = prs.slides.add_slide(prs.slide_layouts[5])
                s1.shapes.title.text = "Department Business Report"
                b = s1.shapes.add_textbox(Inches(0.6), Inches(1.2), Inches(12.0), Inches(0.8))
                b.text_frame.text = (
                    f"{_dept_label(selected_dept['value'])} | {dept_cat_dd.value or 'overview'} | "
                    f"{range_label_map.get((dept_range_dd.value or '30d').strip().lower(), 'Last 30 days')} | "
                    f"{format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)})"
                )
                s_summary = prs.slides.add_slide(prs.slide_layouts[5])
                s_summary.shapes.title.text = "Executive Summary"
                sb = s_summary.shapes.add_textbox(Inches(0.6), Inches(1.2), Inches(12.0), Inches(3.2))
                stf = sb.text_frame
                stf.word_wrap = True
                stf.text = (
                    f"Generated by: {getattr(current_user, 'full_name', 'Unknown')}\n"
                    f"Records: {stats['records']}\n"
                    f"Expenses: {stats['expense_count']} ({currency}{stats['expense_total']:,.2f})\n"
                    f"Invoices: {stats['invoice_count']} ({currency}{stats['invoice_total']:,.2f})\n"
                    f"Journals: {stats['journal_count']} | Bills: {stats['bills_count']} ({currency}{stats['bills_total']:,.2f})\n"
                    f"Budgets: {stats['budget_count']}"
                )
                s2 = prs.slides.add_slide(prs.slide_layouts[5])
                s2.shapes.title.text = "Top Records"
                tb = s2.shapes.add_textbox(Inches(0.6), Inches(1.0), Inches(12.0), Inches(5.8))
                tf = tb.text_frame
                tf.word_wrap = True
                preview = rows[1:21]
                if not preview:
                    tf.text = "No records for your department/category."
                else:
                    tf.text = "Preview:"
                    for r in preview:
                        p = tf.add_paragraph()
                        p.text = " | ".join(str(x) for x in r[1:])
                        p.font.size = Pt(12)
                bio = BytesIO()
                prs.save(bio)
                return bio.getvalue()

            async def _export_department_report(_):
                dept_err_t.value = ""
                dept_ok_t.value = ""
                if not is_admin and not my_dept_id:
                    dept_err_t.value = "Your user profile is not linked to a department."
                    page.update()
                    return
                category_key = (dept_cat_dd.value or "overview").strip().lower()
                rows = _dept_rows(category_key)
                analytics_rows = _dept_analytics_rows(category_key)
                metadata = build_report_metadata(
                    auth,
                    report_family="accounts",
                    report_type=category_key,
                    report_name="Department Report",
                    export_format=(dept_fmt_dd.value or "excel").strip().lower(),
                    filters={
                        "category": category_key,
                        "range": dept_range_dd.value or "30d",
                        "department": selected_dept["value"],
                    },
                    department_name=_dept_label(selected_dept["value"]),
                )
                fmt = (dept_fmt_dd.value or "excel").strip().lower()
                try:
                    if fmt == "word":
                        data = _to_docx(rows)
                        ext = ".docx"
                    elif fmt == "powerpoint":
                        data = _to_pptx(rows)
                        ext = ".pptx"
                    elif fmt == "csv":
                        data = analytics_rows_to_csv_bytes(analytics_rows)
                        ext = ".csv"
                    elif fmt == "json":
                        data = analytics_run_to_json_bytes(metadata, analytics_rows)
                        ext = ".json"
                    else:
                        data = _to_xlsx(rows)
                        ext = ".xlsx"
                except Exception as ex:
                    dept_err_t.value = (
                        "Report export dependency missing (python-docx/openpyxl/python-pptx). "
                        f"{ex}"
                    )
                    page.update()
                    return
                fname = build_export_file_name("accounts", category_key, ext)
                try:
                    await save_file_to_user(
                        page,
                        dialog_title="Save Department Report",
                        file_name=fname,
                        source_bytes=data,
                    )
                    reporting_svc.persist_report(
                        metadata,
                        analytics_rows,
                        file_name=fname,
                        summary=_summary_stats(rows),
                    )
                    dept_ok_t.value = f"Report generated ({ext})."
                except Exception as ex:
                    dept_err_t.value = str(ex)
                page.update()

            async def _dept_smoke_test(_):
                dept_err_t.value = ""
                dept_ok_t.value = ""
                rows = _dept_rows((dept_cat_dd.value or "overview").strip().lower())
                if len(rows) <= 1:
                    dept_err_t.value = "Smoke test needs at least one record in the selected scope/filter."
                    page.update()
                    return
                results = []
                try:
                    docx_bytes = _to_docx(rows)
                    results.append(("word", len(docx_bytes)))
                except Exception as ex:
                    dept_err_t.value = f"Word smoke test failed: {ex}"
                    page.update()
                    return
                try:
                    xlsx_bytes = _to_xlsx(rows)
                    results.append(("excel", len(xlsx_bytes)))
                except Exception as ex:
                    dept_err_t.value = f"Excel smoke test failed: {ex}"
                    page.update()
                    return
                try:
                    pptx_bytes = _to_pptx(rows)
                    results.append(("powerpoint", len(pptx_bytes)))
                except Exception as ex:
                    dept_err_t.value = f"PowerPoint smoke test failed: {ex}"
                    page.update()
                    return
                if any(size <= 0 for _, size in results):
                    dept_err_t.value = "Smoke test failed: one or more exports generated empty output."
                else:
                    details = ", ".join(f"{name}:{size}b" for name, size in results)
                    dept_ok_t.value = f"Smoke test passed ({len(rows)-1} records) -> {details}"
                page.update()

            async def _print_dept_preview_async():
                dept_err_t.value = ""
                dept_ok_t.value = ""
                rows = _dept_rows((dept_cat_dd.value or "overview").strip().lower())
                if len(rows) <= 1:
                    dept_err_t.value = "Nothing to print for selected scope/filter."
                    page.update()
                    return
                fmt = (dept_fmt_dd.value or "excel").strip().lower()
                body_rows = "\n".join(
                    "<tr>"
                    + "".join(f"<td>{html_escape(str(c))}</td>" for c in row)
                    + "</tr>"
                    for row in rows[1 : dept_preview_state["rows"] + 1]
                )
                dept_lbl = html_escape(_dept_label(selected_dept["value"]))
                cat_lbl = html_escape(
                    str(dept_category_map.get((dept_cat_dd.value or "overview"), "Overview"))
                )
                range_lbl = html_escape(
                    str(
                        range_label_map.get(
                            (dept_range_dd.value or "30d").strip().lower(),
                            "Last 30 days",
                        )
                    )
                )
                gen_lbl = html_escape(
                    f'{format_now(auth, "%Y-%m-%d %H:%M")} ({timezone_label(auth)})'
                )
                html = f"""<!doctype html>
<html><head><meta charset='utf-8'><title>Department Report</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 20px; }}
h1 {{ margin: 0 0 8px 0; font-size: 18px; }}
.meta {{ color: #555; font-size: 12px; margin-bottom: 12px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
th,td {{ border: 1px solid #cbd5e1; padding: 6px; text-align: left; vertical-align: top; }}
th {{ background: #f1f5f9; }}
</style></head><body>
<h1>Department Report ({html_escape(fmt.upper())})</h1>
<div class='meta'>
Department: {dept_lbl} |
Category: {cat_lbl} |
Range: {range_lbl} |
Generated: {gen_lbl}
</div>
<table>
<thead><tr>{"".join(f"<th>{html_escape(str(h))}</th>" for h in rows[0])}</tr></thead>
<tbody>{body_rows}</tbody>
</table>
<script>window.print();</script>
</body></html>"""
                try:
                    await launch_html_print_window(page, html)
                    dept_ok_t.value = "Print window opened — use your browser’s print dialog if needed."
                except Exception as ex:
                    dept_err_t.value = f"Print failed: {ex}"
                page.update()

            def _save_dept_preset(_=None):
                dept_err_t.value = ""
                dept_ok_t.value = ""
                name = (dept_preset_name.value or "").strip()
                if not name:
                    dept_err_t.value = "Preset name is required."
                    page.update()
                    return
                items = _load_dept_presets()
                existing = next((p for p in items if str(p.get("name", "")).strip().lower() == name.lower()), None)
                payload = {
                    "name": name,
                    "category": dept_cat_dd.value or "overview",
                    "range": dept_range_dd.value or "30d",
                    "format": dept_fmt_dd.value or "excel",
                    "dept": selected_dept["value"],
                    "updated_at": datetime.now().isoformat(),
                    "updated_by": getattr(current_user, "full_name", "Unknown"),
                }
                if existing:
                    existing.update(payload)
                    dept_ok_t.value = "Preset updated."
                else:
                    payload["id"] = max([int(p.get("id", 0) or 0) for p in items] + [0]) + 1
                    items.append(payload)
                    dept_ok_t.value = "Preset saved."
                _save_dept_presets(items)
                dept_preset_name.value = ""
                _refresh_dept_presets_dd()
                page.update()

            def _apply_dept_preset(_=None):
                dept_err_t.value = ""
                dept_ok_t.value = ""
                if not dept_preset_dd.value:
                    dept_err_t.value = "Select a preset."
                    page.update()
                    return
                items = _load_dept_presets()
                row = next((p for p in items if str(p.get("id")) == str(dept_preset_dd.value)), None)
                if not row:
                    dept_err_t.value = "Preset not found."
                    page.update()
                    return
                chosen_cat = str(row.get("category") or "overview")
                dept_cat_dd.value = chosen_cat if chosen_cat in dept_category_map else "overview"
                dept_range_dd.value = str(row.get("range") or "30d")
                dept_fmt_dd.value = str(row.get("format") or "excel")
                if is_admin:
                    chosen_scope = str(row.get("dept") or row.get("dept_scope") or selected_dept["value"] or "all")
                    selected_dept["value"] = _normalize_dept_scope(chosen_scope)
                    dept_scope_dd.value = selected_dept["value"]
                _render_dept_preview()
                dept_ok_t.value = f"Applied preset: {row.get('name', 'Preset')}"
                page.update()

            def _delete_dept_preset(_=None):
                dept_err_t.value = ""
                dept_ok_t.value = ""
                if not dept_preset_dd.value:
                    dept_err_t.value = "Select a preset to delete."
                    page.update()
                    return
                items = _load_dept_presets()
                new_items = [p for p in items if str(p.get("id")) != str(dept_preset_dd.value)]
                if len(new_items) == len(items):
                    dept_err_t.value = "Preset not found."
                    page.update()
                    return
                _save_dept_presets(new_items)
                dept_preset_dd.value = None
                _refresh_dept_presets_dd()
                dept_ok_t.value = "Preset deleted."
                page.update()

            def _set_dept_scope(_=None):
                if not is_admin:
                    return
                selected_dept["value"] = _normalize_dept_scope(str(dept_scope_dd.value or "all"))
                dept_scope_dd.value = selected_dept["value"]
                dept_err_t.value = ""
                dept_ok_t.value = ""
                _render_dept_preview()
                page.update()

            dept_scope_dd.on_select = _set_dept_scope
            dept_cat_dd.on_select = lambda e: (_render_dept_preview(), page.update())
            dept_range_dd.on_select = lambda e: (_render_dept_preview(), page.update())
            dept_fmt_dd.on_select = lambda e: (_render_dept_preview(), page.update())
            dept_preview_rows_dd = themed_dropdown(
                label="Preview rows",
                value=str(dept_preview_state["rows"]),
                options=[
                    ft.DropdownOption(key="10", text="10"),
                    ft.DropdownOption(key="25", text="25"),
                    ft.DropdownOption(key="50", text="50"),
                ],
                on_select=lambda e: _set_dept_preview_rows(e.control.value),
                width=140,
                dense=True,
            )

            def _toggle_grid_preview(e):
                dept_preview_state["show_grid"] = bool(getattr(e.control, "value", False))
                _render_dept_preview()
                page.update()

            grid_preview_sw = ft.Switch(
                label="Show spreadsheet preview",
                value=False,
                active_color=PRIMARY,
            )
            grid_preview_sw.on_change = _toggle_grid_preview

            content.controls += [
                divider(),
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("Department Report Export", color=P("text"), size=15, weight=ft.FontWeight.W_600),
                            dept_info_t,
                            ft.Text(
                                "Categories shown are based on your role/module access and include only records created by users in your department.",
                                color=P("muted"),
                                size=10,
                            ),
                            *(
                                [
                                    ft.Text(
                                        f"Department scope is locked to: {_dept_label(selected_dept['value'])}.",
                                        color=P("muted"),
                                        size=10,
                                    )
                                ]
                                if not is_admin
                                else []
                            ),
                            ft.Row(
                                [
                                    dept_scope_dd,
                                    dept_cat_dd,
                                    dept_range_dd,
                                    dept_fmt_dd,
                                    dept_preview_rows_dd,
                                    grid_preview_sw,
                                ],
                                spacing=10,
                                wrap=False,
                                scroll=ft.ScrollMode.AUTO,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                alignment=ft.MainAxisAlignment.START,
                            ),
                            ft.Container(
                                content=ft.Column(
                                    [
                                        ft.Text("Selected Report Preview", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                                        dept_preview_col,
                                    ],
                                    spacing=8,
                                    tight=True,
                                ),
                                border=ft.Border.all(1, P("border")),
                                border_radius=10,
                                padding=ft.Padding.all(12),
                            ),
                            ft.Row(
                                [
                                    dept_preset_name,
                                    ft.OutlinedButton("Save Preset", icon=ft.Icons.BOOKMARK_ADD_OUTLINED, on_click=_save_dept_preset),
                                ],
                                spacing=8,
                                wrap=False,
                                scroll=ft.ScrollMode.AUTO,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                alignment=ft.MainAxisAlignment.START,
                            ),
                            ft.Row(
                                [
                                    dept_preset_dd,
                                    ft.OutlinedButton("Apply Preset", icon=ft.Icons.PLAYLIST_ADD_CHECK_CIRCLE_OUTLINED, on_click=_apply_dept_preset),
                                    ft.OutlinedButton("Delete Preset", icon=ft.Icons.DELETE_OUTLINE, on_click=_delete_dept_preset),
                                ],
                                spacing=8,
                                wrap=False,
                                scroll=ft.ScrollMode.AUTO,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                alignment=ft.MainAxisAlignment.START,
                            ),
                            ft.Row(
                                [
                                    btn_primary(
                                        "Generate Department Report",
                                        icon=ft.Icons.DOWNLOAD_OUTLINED,
                                        on_click=lambda e: page.run_task(_export_department_report, e),
                                        color=PRIMARY,
                                    ),
                                    ft.OutlinedButton(
                                        "Run Smoke Test",
                                        icon=ft.Icons.FACT_CHECK_OUTLINED,
                                        on_click=lambda e: page.run_task(_dept_smoke_test, e),
                                    ),
                                    ft.OutlinedButton(
                                        "Print",
                                        icon=ft.Icons.PRINT_OUTLINED,
                                        on_click=lambda _: page.run_task(_print_dept_preview_async),
                                    ),
                                ],
                                spacing=10,
                                wrap=False,
                                scroll=ft.ScrollMode.AUTO,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                alignment=ft.MainAxisAlignment.START,
                            ),
                            ft.Column(
                                [dept_err_t, dept_ok_t],
                                spacing=4,
                                tight=True,
                            ),
                        ],
                        spacing=10,
                        tight=True,
                        expand=False,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=16,
                    padding=ft.Padding.only(left=18, right=18, top=18, bottom=22),
                ),
            ]
            _refresh_dept_presets_dd()
            _render_dept_preview()

    # ── Owe & Owed ────────────────────────────────────────────────────────────
    def show_owe_owed():
        content.controls.clear()
        bills = svc.get_bills()
        invoices = inv_svc.get_all() if inv_svc else []

        unpaid_bills = [b for b in bills if str(getattr(b, "status", "")).lower() == "unpaid"]
        outstanding_invoices = [
            x for x in invoices
            if str(getattr(x, "status", "")).lower() not in ("paid", "cancelled")
        ]

        payables_total = round(sum(float(getattr(b, "amount", 0.0) or 0.0) for b in unpaid_bills), 2)
        receivables_total = round(sum(float(getattr(x, "total", 0.0) or 0.0) for x in outstanding_invoices), 2)
        net_position = round(receivables_total - payables_total, 2)
        today = date.today()

        def _bucket_days(days: int) -> str:
            if days <= 30:
                return "0-30"
            if days <= 60:
                return "31-60"
            if days <= 90:
                return "61-90"
            return "90+"

        ar_aging = {"0-30": 0.0, "31-60": 0.0, "61-90": 0.0, "90+": 0.0}
        ap_aging = {"0-30": 0.0, "31-60": 0.0, "61-90": 0.0, "90+": 0.0}
        overdue_ar = 0.0
        overdue_ap = 0.0

        for inv in outstanding_invoices:
            due = getattr(inv, "due_date", None)
            amt = float(getattr(inv, "total", 0.0) or 0.0)
            if due:
                age_days = max((today - due).days, 0)
                ar_aging[_bucket_days(age_days)] += amt
                if due < today:
                    overdue_ar += amt
            else:
                ar_aging["0-30"] += amt

        for b in unpaid_bills:
            due = getattr(b, "due_date", None)
            amt = float(getattr(b, "amount", 0.0) or 0.0)
            if due:
                age_days = max((today - due).days, 0)
                ap_aging[_bucket_days(age_days)] += amt
                if due < today:
                    overdue_ap += amt
            else:
                ap_aging["0-30"] += amt

        def _summary_card(title: str, amount: float, accent: str, subtitle: str, icon):
            return ft.Container(
                content=ft.Column(
                    [
                        ft.Row([ft.Icon(icon, color=accent, size=18), ft.Text(title, color=P("text"), size=12, weight=ft.FontWeight.W_600)], spacing=8),
                        ft.Text(f"{currency}{amount:,.2f}", color=accent, size=24, weight=ft.FontWeight.BOLD),
                        ft.Text(subtitle, color=P("muted"), size=11),
                    ],
                    spacing=5,
                ),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=12,
                padding=ft.Padding.all(14),
            )

        def _aging_row(label: str, ar_val: float, ap_val: float) -> ft.Control:
            return ft.Container(
                content=ft.Row(
                    [
                        ft.Text(label, color=P("text"), size=12, expand=2),
                        ft.Text(f"{currency}{ar_val:,.2f}", color=GREEN, size=12, expand=2),
                        ft.Text(f"{currency}{ap_val:,.2f}", color=RED, size=12, expand=2),
                    ],
                    spacing=8,
                ),
                bgcolor=P("accent"),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            )

        def _gauge_card(title: str, value: float, total_base: float, accent: str, icon) -> ft.Control:
            p = min(1.0, max(0.0, (value / total_base) if total_base > 0 else 0.0))
            w, h = 110.0, 70.0
            cx, cy = w / 2, h * 0.88
            r = 34.0
            gauge = cv.Canvas(
                width=w,
                height=h,
                shapes=[
                    cv.Arc(
                        cx - r, cy - r, 2 * r, 2 * r,
                        start_angle=math.pi,
                        sweep_angle=math.pi,
                        paint=ft.Paint(
                            color=P("accent"),
                            stroke_width=8,
                            style=ft.PaintingStyle.STROKE,
                            stroke_cap=ft.StrokeCap.ROUND,
                        ),
                    ),
                    cv.Arc(
                        cx - r, cy - r, 2 * r, 2 * r,
                        start_angle=math.pi,
                        sweep_angle=math.pi * p,
                        paint=ft.Paint(
                            color=accent,
                            stroke_width=8,
                            style=ft.PaintingStyle.STROKE,
                            stroke_cap=ft.StrokeCap.ROUND,
                        ),
                    ),
                ],
            )
            return ft.Container(
                content=ft.Column(
                    [
                        ft.Row([ft.Icon(icon, size=15, color=accent), ft.Text(title, size=10, color=P("muted"), expand=True)], spacing=6),
                        gauge,
                        ft.Text(f"{currency}{value:,.2f}", size=18, color=accent, weight=ft.FontWeight.BOLD),
                    ],
                    spacing=2,
                    tight=True,
                ),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=12,
                padding=ft.Padding.all(12),
            )

        def _aging_graph_section() -> ft.Control:
            labels = ["0-30", "31-60", "61-90", "90+"]
            ar_vals = [ar_aging["0-30"], ar_aging["31-60"], ar_aging["61-90"], ar_aging["90+"]]
            ap_vals = [ap_aging["0-30"], ap_aging["31-60"], ap_aging["61-90"], ap_aging["90+"]]
            max_v = max(ar_vals + ap_vals + [1.0])
            step = max_v / 4 if max_v > 0 else 1.0

            def _bar_row(label: str, ar_v: float, ap_v: float) -> ft.Control:
                ar_w = max(6, int((ar_v / max_v) * 260)) if ar_v > 0 else 6
                ap_w = max(6, int((ap_v / max_v) * 260)) if ap_v > 0 else 6
                return ft.Column(
                    [
                        ft.Text(label, color=P("text"), size=11, weight=ft.FontWeight.W_600),
                        ft.Row(
                            [
                                ft.Container(
                                    content=ft.Text(f"AR {currency}{ar_v:,.0f}", color=P("white"), size=9),
                                    bgcolor=GREEN,
                                    border_radius=6,
                                    padding=ft.Padding.symmetric(horizontal=6, vertical=3),
                                    width=ar_w,
                                ),
                                ft.Container(
                                    content=ft.Text(f"AP {currency}{ap_v:,.0f}", color=P("white"), size=9),
                                    bgcolor=RED,
                                    border_radius=6,
                                    padding=ft.Padding.symmetric(horizontal=6, vertical=3),
                                    width=ap_w,
                                ),
                            ],
                            spacing=8,
                        ),
                    ],
                    spacing=4,
                )

            return ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Aging Graph (Receivables vs Payables)", color=P("text"), size=13, weight=ft.FontWeight.BOLD),
                        ft.Text("Bucketed visual bars for quick risk scanning.", color=P("muted"), size=11),
                        ft.Row(
                            [
                                ft.Container(
                                    content=ft.Row(
                                        [
                                            ft.Container(width=10, height=10, border_radius=2, bgcolor=GREEN),
                                            ft.Text("AR (Owed to us)", color=P("muted"), size=10),
                                        ],
                                        spacing=6,
                                    ),
                                    bgcolor=P("accent"),
                                    border_radius=8,
                                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                ),
                                ft.Container(
                                    content=ft.Row(
                                        [
                                            ft.Container(width=10, height=10, border_radius=2, bgcolor=RED),
                                            ft.Text("AP (We owe)", color=P("muted"), size=10),
                                        ],
                                        spacing=6,
                                    ),
                                    bgcolor=P("accent"),
                                    border_radius=8,
                                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                ),
                            ],
                            spacing=8,
                        ),
                        ft.Row(
                            [
                                ft.Text("0", color=P("muted"), size=9),
                                ft.Text(f"{currency}{step:,.0f}", color=P("muted"), size=9),
                                ft.Text(f"{currency}{step*2:,.0f}", color=P("muted"), size=9),
                                ft.Text(f"{currency}{step*3:,.0f}", color=P("muted"), size=9),
                                ft.Text(f"{currency}{max_v:,.0f}", color=P("muted"), size=9),
                            ],
                            spacing=24,
                        ),
                        *[_bar_row(labels[i], ar_vals[i], ap_vals[i]) for i in range(4)],
                        ft.Text("X-axis: Aging buckets (days) • Width indicates relative amount", color=P("muted"), size=9),
                    ],
                    spacing=8,
                ),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=12,
                padding=ft.Padding.all(14),
            )

        payables_list = ft.Column(
            [
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(f"{b.bill_number} • {b.vendor_name}", color=P("text"), size=12, expand=4),
                            ft.Text(
                                str(b.due_date or "—"),
                                color=RED if (getattr(b, "due_date", None) and b.due_date < today) else P("muted"),
                                size=11,
                                expand=2,
                            ),
                            ft.Text(f"{currency}{float(getattr(b, 'amount', 0.0) or 0.0):,.2f}", color=RED, size=12, expand=2),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("accent"),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                )
                for b in unpaid_bills
            ]
            or [ft.Text("No unpaid bills.", color=P("muted"), size=12)],
            spacing=6,
        )

        receivables_list = ft.Column(
            [
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(f"{x.invoice_number} • {x.customer_name}", color=P("text"), size=12, expand=4),
                            ft.Text(
                                str(x.status),
                                color=RED if (getattr(x, "due_date", None) and x.due_date < today) else AMBER,
                                size=11,
                                expand=2,
                            ),
                            ft.Text(f"{currency}{float(getattr(x, 'total', 0.0) or 0.0):,.2f}", color=GREEN, size=12, expand=2),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("accent"),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                )
                for x in outstanding_invoices
            ]
            or [ft.Text("No outstanding invoices.", color=P("muted"), size=12)],
            spacing=6,
        )

        gauge_base = max(receivables_total + payables_total, 1.0)
        def _build_speedometer_section() -> ft.Control:
            return ft.Column(
                [
                    ft.ResponsiveRow(
                        [
                            ft.Container(col={"sm": 12, "md": 6}, content=_summary_card("We Owe (Payables)", payables_total, RED, f"{len(unpaid_bills)} unpaid bill(s)", ft.Icons.MONEY_OFF_CSRED_OUTLINED)),
                            ft.Container(col={"sm": 12, "md": 6}, content=_summary_card("Owed To Us (Receivables)", receivables_total, GREEN, f"{len(outstanding_invoices)} outstanding invoice(s)", ft.Icons.REQUEST_QUOTE_OUTLINED)),
                        ],
                        spacing=10,
                        run_spacing=10,
                    ),
                    ft.ResponsiveRow(
                        [
                            ft.Container(col={"sm": 12, "md": 4}, content=_gauge_card("Net Position", abs(net_position), gauge_base, GREEN if net_position >= 0 else RED, ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED)),
                            ft.Container(col={"sm": 12, "md": 4}, content=_gauge_card("Overdue Receivables", overdue_ar, max(receivables_total, 1.0), RED if overdue_ar > 0 else GREEN, ft.Icons.WARNING_AMBER_OUTLINED)),
                            ft.Container(col={"sm": 12, "md": 4}, content=_gauge_card("Overdue Payables", overdue_ap, max(payables_total, 1.0), RED if overdue_ap > 0 else GREEN, ft.Icons.EVENT_BUSY_OUTLINED)),
                        ],
                        spacing=10,
                        run_spacing=10,
                    ),
                ],
                spacing=10,
            )

        def _build_graph_section() -> ft.Control:
            return ft.Column(
                [
                    _aging_graph_section(),
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text("Aging Analysis (Industry Standard)", color=P("text"), size=13, weight=ft.FontWeight.BOLD),
                                ft.Row(
                                    [
                                        ft.Text("Age Bucket", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                                        ft.Text("Receivables", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                                        ft.Text("Payables", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                                    ],
                                    spacing=8,
                                ),
                                _aging_row("0-30 days", ar_aging["0-30"], ap_aging["0-30"]),
                                _aging_row("31-60 days", ar_aging["31-60"], ap_aging["31-60"]),
                                _aging_row("61-90 days", ar_aging["61-90"], ap_aging["61-90"]),
                                _aging_row("90+ days", ar_aging["90+"], ap_aging["90+"]),
                            ],
                            spacing=8,
                        ),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=12,
                        padding=ft.Padding.all(14),
                    ),
                ],
                spacing=10,
            )

        def _build_details_section() -> ft.Control:
            return ft.Column(
                [
                    divider(),
                    ft.Text("Payables Details", color=P("text"), size=13, weight=ft.FontWeight.BOLD),
                    payables_list,
                    divider(),
                    ft.Text("Receivables Details", color=P("text"), size=13, weight=ft.FontWeight.BOLD),
                    receivables_list,
                ],
                spacing=0,
            )

        mode_host = ft.Column(spacing=10)
        mode_label = ft.Text("", color=P("muted"), size=11)

        def _render_mode():
            mode_host.controls.clear()
            mv = view_mode_state["value"]
            if mv == "details_graph":
                mode_host.controls.extend([_build_details_section(), _build_graph_section()])
                mode_label.value = "Current Preset: Audit (Details + Charts)"
            elif mv == "graph_details":
                mode_host.controls.extend([_build_graph_section(), _build_details_section()])
                mode_label.value = "Current Preset: Analyst (Graphs + Details)"
            elif mv == "dashboard_details":
                mode_host.controls.extend([_build_speedometer_section(), _build_details_section()])
                mode_label.value = "Current Preset: Manager (Speedometer Dashboard + Details)"
            elif mv == "dashboard_only":
                mode_host.controls.extend([_build_speedometer_section()])
                mode_label.value = "Current Preset: Executive (Speedometer Dashboard)"
            elif mv == "graph_dashboard":
                mode_host.controls.extend([_build_speedometer_section(), _build_graph_section()])
                mode_label.value = "Current Preset: Graph + Dashboard"
            else:
                mode_host.controls.extend([_build_graph_section(), _build_details_section()])
                mode_label.value = "Current Preset: Analyst (Graphs + Details)"
        _render_mode()

        content.controls += [
            ft.Container(
                content=ft.Row(
                    [
                        ft.Text("Presentation Mode", color=P("muted"), size=11),
                        mode_label,
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=12,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            ),
            mode_host,
        ]

    # ── Expense Limits ────────────────────────────────────────────────────
    def show_expense_limits():
        content.controls.clear()
        if not limit_svc or not user_svc:
            content.controls.append(ft.Text("Expense Limits not configured",
                                           color=P("muted"), size=13))
            return
            
        users = user_svc.get_all_users()
        user_dd = themed_dropdown(
            label="Apply to User (optional)",
            options=[
                ft.DropdownOption(key="", text="— All / By Role —"),
                *[ft.DropdownOption(
                    key=str(u.id),
                    text=f"{u.full_name} ({ROLE_LABELS[u.role]})")
                  for u in users],
            ],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"),
            focused_border_color=PRIMARY,
            border_radius=10, expand=True,
        )
        role_dd = themed_dropdown(
            label="Apply to Role (optional)",
            options=[
                ft.DropdownOption(key="", text="— All roles —"),
                *[ft.DropdownOption(key=r, text=ROLE_LABELS[r])
                  for r in ROLES],
            ],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"),
            focused_border_color=PRIMARY,
            border_radius=10, expand=True,
        )
        cat_dd = themed_dropdown(
            label="Category",
            options=[ft.DropdownOption(key="all", text="All")] +
                    [ft.DropdownOption(key=c, text=c)
                     for c in EXPENSE_CATEGORIES],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"),
            focused_border_color=PRIMARY,
            border_radius=10, expand=True,
            value="all",
        )
        f_daily   = field("Daily Limit",   "e.g. 100",
                          keyboard=ft.KeyboardType.NUMBER)
        f_monthly = field("Monthly Limit", "e.g. 2000",
                          keyboard=ft.KeyboardType.NUMBER)
        f_yearly  = field("Yearly Limit",  "e.g. 20000",
                          keyboard=ft.KeyboardType.NUMBER)

        err_lim = ft.Text("", color=RED, size=12)
        ok_lim  = ft.Text("", color=GREEN, size=12)
        lim_col = ft.Column(spacing=6)

        def refresh_limits():
            lim_col.controls.clear()
            limits = limit_svc.get_all()
            if not limits:
                lim_col.controls.append(
                    ft.Text("No limits set.", color=P("muted"), size=13))
                return

            lim_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Text("Applies To", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=3),
                    ft.Text("Category",  color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Daily",     color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Monthly",   color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Yearly",    color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("",          color=P("muted"), size=11,
                            expand=1),
                ], spacing=8),
                bgcolor=P("accent"), border_radius=10,
                padding=ft.Padding.symmetric(
                    horizontal=16, vertical=10),
            ))

            for lim in limits:
                if lim.user_id:
                    try:
                        u = user_svc.get_by_id(lim.user_id)
                        applies = f"👤 {u.full_name}"
                    except Exception:
                        applies = f"User #{lim.user_id}"
                elif lim.role:
                    applies = f"🏷 {ROLE_LABELS.get(lim.role, lim.role)}"
                else:
                    applies = "🌐 All Users"

                lim_col.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Text(applies, color=P("text"),
                                size=13, expand=3),
                        ft.Container(
                            content=status_badge(
                                "All" if lim.category == "all"
                                else lim.category,
                                color=AMBER),
                            expand=2,
                        ),
                        ft.Text(
                            f"{currency}{lim.daily:,.2f}"
                            if lim.daily else "—",
                            color=BLUE, size=13, expand=2),
                        ft.Text(
                            f"{currency}{lim.monthly:,.2f}"
                            if lim.monthly else "—",
                            color=BLUE, size=13, expand=2),
                        ft.Text(
                            f"{currency}{lim.yearly:,.2f}"
                            if lim.yearly else "—",
                            color=BLUE, size=13, expand=2),
                        ft.IconButton(
                            ft.Icons.DELETE_OUTLINE,
                            icon_color=RED, icon_size=16,
                            on_click=lambda e, lid=lim.id: (
                                limit_svc.delete_limit(lid),
                                refresh_limits(), page.update()),
                            expand=1,
                        ),
                    ], spacing=8),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=16,
                    padding=ft.Padding.symmetric(
                        horizontal=16, vertical=11),
                ))

        def save_limit(_):
            err_lim.value = ok_lim.value = ""
            try:
                daily   = float(f_daily.value)   if f_daily.value.strip()   else None
                monthly = float(f_monthly.value) if f_monthly.value.strip() else None
                yearly  = float(f_yearly.value)  if f_yearly.value.strip()  else None
            except ValueError:
                err_lim.value = "Enter valid numbers."
                page.update(); return

            if daily is None and monthly is None and yearly is None:
                err_lim.value = "Set at least one limit."
                page.update(); return

            uid  = int(user_dd.value) if user_dd.value else None
            role = role_dd.value or None
            cat  = cat_dd.value or "all"

            try:
                limit_svc.set_limit(
                    category=cat, daily=daily,
                    monthly=monthly, yearly=yearly,
                    user_id=uid, role=role)
                ok_lim.value = "✓ Limit saved."
                for f in (f_daily, f_monthly, f_yearly):
                    f.value = ""
                user_dd.value = role_dd.value = None
                cat_dd.value = "all"
                err_lim.value = ""
                refresh_limits(); page.update()
            except Exception as e:
                err_lim.value = str(e); page.update()

        refresh_limits()
        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Set Expense Limit", color=P("text"),
                            size=13, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Leave User and Role blank to apply to everyone. "
                        "User-specific limits take priority over role limits.",
                        color=P("muted"), size=12),
                    ft.Row([user_dd, role_dd, cat_dd], spacing=10),
                    ft.Row([f_daily, f_monthly, f_yearly], spacing=10),
                    ft.Row([
                        btn_primary("Save Limit",
                                    icon=ft.Icons.SAVE_OUTLINED,
                                    on_click=save_limit),
                        err_lim, ok_lim,
                    ], spacing=10),
                ], spacing=10),
                padding=16,
            ),
            ft.Text("Current Limits", color=P("text"), size=13,
                    weight=ft.FontWeight.W_600),
            lim_col,
        ]

    # ── Router ────────────────────────────────────────────────────────────────
    def load_content():
        t = active_tab[0]
        if t == "chart":    show_chart()
        elif t == "limits":  show_expense_limits()
        elif t == "journal": show_journal()
        elif t == "bills":   show_bills()
        elif t == "claims":  show_claims()
        elif t == "documents": show_documents()
        elif t == "bank":    show_bank()
        elif t == "budgets": show_budgets()
        elif t == "assets":  show_assets()
        elif t == "reports": show_reports()
        elif t == "owe_owed": show_owe_owed()

        # Apply view presets only to analysis-heavy tabs.
        mode = view_mode_state["value"]
        analytical_tabs = {"chart", "reports", "owe_owed"}
        if t in analytical_tabs and t != "owe_owed":
            details_controls = list(content.controls)
            content.controls.clear()
            if mode == "dashboard_only":
                content.controls.append(_accounts_dashboard_panel())
            elif mode == "dashboard_details":
                content.controls.extend([_accounts_dashboard_panel(), divider(), *details_controls])
            elif mode == "graph_details":
                content.controls.extend([_accounts_graph_panel(), divider(), *details_controls])
            elif mode == "details_graph":
                content.controls.extend([*details_controls, divider(), _accounts_graph_panel()])
            else:
                content.controls.extend(details_controls)

    _tab_keys = {k for k, _ in TABS}
    if initial_tab and initial_tab in _tab_keys:
        active_tab[0] = initial_tab

    build_tabs()
    load_content()

    return ft.Container(
        expand=False,
        alignment=ft.Alignment.TOP_LEFT,
        content=ft.Column(
            [
                section_title("Accounts"),
                divider(),
                ft.Container(
                    content=tabs_row,
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                ),
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text("View Preset", color=P("muted"), size=11),
                            view_mode_dd,
                            ft.Container(
                                content=ft.Text(
                                    "Executive for KPIs, Analyst for trend + line-item drilldown.",
                                    color=P("muted"),
                                    size=10,
                                ),
                                expand=True,
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                ),
                content,
            ],
            spacing=14,
            tight=True,
            expand=False,
            horizontal_alignment=ft.CrossAxisAlignment.START,
        ),
    )
