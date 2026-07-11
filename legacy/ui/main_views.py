from datetime import datetime, timedelta
import math
import json
import os
from typing import Callable

import flet as ft
from flet import canvas as cv
from services.services import (
    AuthService, UserManagementService,
    InventoryService, SalesService,
    ExpenseService, FinanceService, InvoiceService,
)
from models.models import Sale, DiscountRequest
from ui.theme import (
    field,
    page_header,
    divider,
    section_title,
    card,
    P,
    PRIMARY,
    GREEN,
    RED,
    AMBER,
    BLUE,
    themed_dropdown,
)
from ui.responsive import layout_tier
from ui.mobile_shell import build_business_pulse_card, compose_business_pulse
from ui.pagination_controls import pagination_row


def _sales_spark_svg_path(all_sales, today=None) -> str:
    """SVG path for a 7-day revenue sparkline."""
    today = today or datetime.now().date()
    day_rev: dict[str, float] = {}
    for s in all_sales:
        dt = getattr(s, "created_at", None)
        if not dt:
            continue
        d = dt.date().isoformat()
        day_rev[d] = day_rev.get(d, 0.0) + float(getattr(s, "total_revenue", 0.0) or 0.0)
    spark_vals = [
        day_rev.get((today - timedelta(days=i)).isoformat(), 0.0)
        for i in range(6, -1, -1)
    ]
    max_val = max(spark_vals) if spark_vals else 0.0
    spark_points: list[tuple[float, float]] = []
    for idx, v in enumerate(spark_vals):
        x = idx * 20
        y = 26 if max_val <= 0 else 26 - (v / max_val) * 22
        spark_points.append((x, y))
    if not spark_points:
        return "M 0 26 L 120 26"
    return " ".join(
        f"{'M' if i == 0 else 'L'} {x:.1f} {y:.1f}" for i, (x, y) in enumerate(spark_points)
    )


# ── DASHBOARD ─────────────────────────────────────────────────────────────────

def build_dashboard(
    fin: FinanceService,
                    inv: InventoryService,
    currency="$",
    *,
    auth: AuthService | None = None,
    on_navigate: Callable[..., None] | None = None,
    page: ft.Page | None = None,
) -> ft.Column:
    s = fin.summary()

    def _card(inner: ft.Control, *, expand: bool = False, pad=20) -> ft.Container:
        """expand=False by default — avoids one huge empty panel in a scroll Column."""
        return card(inner, padding=pad, expand=expand)

    recent = fin.recent_activity(12)
    sales_recent = recent.get("sales", [])
    exps_recent = recent.get("expenses", [])
    activity_items: list[tuple[str, object]] = (
        [("sale", s) for s in sales_recent] + [("exp", e) for e in exps_recent]
    )
    activity_items.sort(
        key=lambda t: getattr(t[1], "created_at", None) or datetime.min,
        reverse=True,
    )
    activity_items = activity_items[:10]

    low = inv.get_low_stock()
    inv_stats = inv.inventory_summary()
    all_products = inv.get_page(1, page_size=5).items
    n_products = int(inv_stats.get("total_products", 0) or 0)
    good_skus = max(0, n_products - int(inv_stats.get("low_stock", 0) or 0))
    margin_pct = float(s.get("margin", 0) or 0)

    n_skus = max(n_products, 1)
    stock_ratio = good_skus / n_skus
    margin_ring = min(1.0, max(0.0, margin_pct / 100.0))
    avg_order = float(s.get("avg_order", 0) or 0)
    max_order_v = float(s.get("max_order", 0) or 0)
    if max_order_v <= 0:
        avg_ring = 1.0 if avg_order > 0 else 0.0
    else:
        avg_ring = min(1.0, avg_order / max_order_v)
    sales_count = int(s.get("sales_count", 0) or 0)
    expense_count = int(s.get("expense_count", 0) or 0)
    sales_ring = min(1.0, sales_count / 100.0)
    expense_ring = min(1.0, expense_count / 100.0)

    avg_val_txt = f"{currency}{avg_order:,.0f}"

    def _kpi_chip(label: str, value: str, note: str, accent: str, icon: str) -> ft.Container:
        return _card(
            ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(icon, color=accent, size=16),
                            ft.Text(label, size=11, color=P("muted"), expand=True),
                        ],
                        spacing=6,
                    ),
                    ft.Container(height=6),
                    ft.Text(value, size=22, color=P("text"), weight=ft.FontWeight.W_600),
                    ft.Text(note, size=10, color=P("muted")),
                ],
                spacing=0,
                tight=True,
            ),
            pad=14,
            expand=True,
        )

    def _modern_kpi(label: str, value: str, note: str, accent: str, icon: str) -> ft.Container:
        return ft.Container(
            expand=True,
            content=ft.Container(
                expand=True,
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Icon(icon, size=15, color=accent),
                                ft.Text(label, size=10, color=P("muted"), expand=True),
                ft.Container(
                                    width=8,
                                    height=8,
                                    border_radius=4,
                                    bgcolor=accent,
                                ),
                            ],
                            spacing=6,
                        ),
                        ft.Container(height=8),
                        ft.Text(value, size=22, color=P("text"), weight=ft.FontWeight.W_600),
                        ft.Container(height=2),
                        ft.Text(note, size=10, color=P("muted")),
                    ],
                    spacing=0,
                    tight=True,
                ),
                padding=ft.Padding.all(14),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=14,
            ),
        )

    def _speedometer_kpi(
        label: str,
        value: str,
        note: str,
        progress: float,
        accent: str,
        icon: str,
    ) -> ft.Container:
        p = min(1.0, max(0.0, float(progress)))
        w, h = 110.0, 70.0
        cx, cy = w / 2, h * 0.88
        r = 34.0
        sweep = math.pi * p
        gauge = cv.Canvas(
            width=w,
            height=h,
            shapes=[
                cv.Arc(
                    cx - r,
                    cy - r,
                    2 * r,
                    2 * r,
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
                    cx - r,
                    cy - r,
                    2 * r,
                    2 * r,
                    start_angle=math.pi,
                    sweep_angle=sweep,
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
            expand=True,
            content=ft.Container(
                expand=True,
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Icon(icon, size=15, color=accent),
                                ft.Text(label, size=10, color=P("muted"), expand=True),
                            ],
                            spacing=6,
                        ),
                        ft.Container(height=4),
                        gauge,
                        ft.Container(height=2),
                        ft.Text(value, size=20, color=P("text"), weight=ft.FontWeight.W_600),
                        ft.Text(note, size=10, color=P("muted")),
                    ],
                    spacing=0,
                    tight=True,
                ),
                padding=ft.Padding.all(14),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=14,
            ),
        )

    def _build_top_metrics(view_mode: str) -> ft.Control:
        # Row + expand=True on each child → equal fifths (12-column grid cannot split 5 evenly).
        def _eq5(*controls: ft.Control) -> ft.Row:
            return ft.Row(list(controls), spacing=10, expand=True)

        if view_mode == "classic":
            return _eq5(
                ft.Container(expand=True, content=_kpi_chip(
                    "Net margin",
                    f"{margin_pct:.1f}%",
                    "Net after expenses / revenue",
                    AMBER,
                    ft.Icons.INSIGHTS_OUTLINED,
                )),
                ft.Container(expand=True, content=_kpi_chip(
                    "Avg order",
                    avg_val_txt,
                    "Rolling average",
                    BLUE,
                    ft.Icons.SHOPPING_BAG_OUTLINED,
                )),
                ft.Container(expand=True, content=_kpi_chip(
                    "Stock health",
                    f"{good_skus}/{len(all_products)}",
                    "Above minimum",
                    GREEN,
                    ft.Icons.INVENTORY_2_OUTLINED,
                )),
                ft.Container(expand=True, content=_kpi_chip(
                    "Sales",
                    str(sales_count),
                    "Sale records",
                    GREEN,
                    ft.Icons.SHOPPING_CART_OUTLINED,
                )),
                ft.Container(expand=True, content=_kpi_chip(
                    "Expenses",
                    str(expense_count),
                    "Expense entries",
                    RED,
                    ft.Icons.RECEIPT_LONG_OUTLINED,
                )),
            )

        if view_mode == "speedometer":
            return _eq5(
                _speedometer_kpi(
                    "Net margin",
                    f"{margin_pct:.1f}%",
                    "Net after expenses / revenue",
                    margin_ring,
                    AMBER,
                    ft.Icons.INSIGHTS_OUTLINED,
                ),
                _speedometer_kpi(
                    "Avg order",
                    avg_val_txt,
                    "Rolling average",
                    avg_ring,
                    BLUE,
                    ft.Icons.SHOPPING_BAG_OUTLINED,
                ),
                _speedometer_kpi(
                    "Stock health",
                    f"{good_skus}/{len(all_products)}",
                    "Above minimum",
                    stock_ratio,
                    GREEN,
                    ft.Icons.INVENTORY_2_OUTLINED,
                ),
                _speedometer_kpi(
                    "Sales",
                    str(sales_count),
                    "Sale records",
                    sales_ring,
                    GREEN,
                    ft.Icons.SHOPPING_CART_OUTLINED,
                ),
                _speedometer_kpi(
                    "Expenses",
                    str(expense_count),
                    "Expense entries",
                    expense_ring,
                    RED,
                    ft.Icons.RECEIPT_LONG_OUTLINED,
                ),
            )

        return _eq5(
            _modern_kpi(
                "Net margin",
                f"{margin_pct:.1f}%",
                "Net after expenses / revenue",
                AMBER,
                ft.Icons.INSIGHTS_OUTLINED,
            ),
            _modern_kpi(
                "Avg order",
                avg_val_txt,
                "Rolling average",
                BLUE,
                ft.Icons.SHOPPING_BAG_OUTLINED,
            ),
            _modern_kpi(
                "Stock health",
                f"{good_skus}/{len(all_products)}",
                "Above minimum",
                GREEN,
                ft.Icons.INVENTORY_2_OUTLINED,
            ),
            _modern_kpi(
                "Sales",
                str(sales_count),
                "Sale records",
                GREEN,
                ft.Icons.SHOPPING_CART_OUTLINED,
            ),
            _modern_kpi(
                "Expenses",
                str(expense_count),
                "Expense entries",
                RED,
                ft.Icons.RECEIPT_LONG_OUTLINED,
            ),
        )

    top_metrics_host = ft.Container(content=_build_top_metrics("speedometer"))

    top_view_dd = themed_dropdown(
        label="Top cards view",
        value="speedometer",
        dense=True,
        text_size=11,
        width=170,
        options=[
            ft.DropdownOption(key="speedometer", text="Speedometer", style=ft.ButtonStyle(color=P("text"))),
            ft.DropdownOption(key="modern", text="Modern", style=ft.ButtonStyle(color=P("text"))),
            ft.DropdownOption(key="classic", text="Classic", style=ft.ButtonStyle(color=P("text"))),
        ],
        color=P("text"),
        text_style=ft.TextStyle(color=P("text")),
        menu_style=ft.MenuStyle(bgcolor=P("surface"), side=ft.BorderSide(1, P("border"))),
        border_color=P("border"),
        bgcolor=P("surface"),
        on_select=lambda e: (
            setattr(top_metrics_host, "content", _build_top_metrics(e.control.value or "speedometer")),
            e.page.update(),
        ),
    )

    top_metrics_section = _card(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text("Top metrics", size=13, color=P("text"), weight=ft.FontWeight.W_600),
                                ft.Text("Switch between speedometer, modern, and classic KPI views.", size=10, color=P("muted")),
                            ],
                            spacing=2,
                            tight=True,
                            expand=True,
                        ),
                        top_view_dd,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Container(height=12),
                top_metrics_host,
            ],
            spacing=0,
            tight=True,
        ),
        pad=16,
    )

    rev = float(s["revenue"] or 0)
    exp_amt = float(s["expenses"] or 0)
    net = float(s["net"] or 0)

    finance_grid = ft.ResponsiveRow(
        [
            ft.Container(
                col={"sm": 6, "md": 3},
                height=116,
                content=_card(
                    ft.Column(
                        [
                            ft.Text("Revenue", size=11, color=P("muted")),
                            ft.Container(height=6),
                            ft.Text(f"{currency}{rev:,.0f}", size=24, color=GREEN, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=0,
                        tight=True,
                    ),
                    pad=12,
                ),
            ),
                    ft.Container(
                col={"sm": 6, "md": 3},
                height=116,
                content=_card(
                    ft.Column(
                        [
                            ft.Text("Expenses", size=11, color=P("muted")),
                            ft.Container(height=6),
                            ft.Text(f"{currency}{exp_amt:,.0f}", size=24, color=RED, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=0,
                        tight=True,
                    ),
                    pad=12,
                ),
            ),
            ft.Container(
                col={"sm": 6, "md": 3},
                height=116,
                content=_card(
                    ft.Column(
                        [
                            ft.Text("Net after expenses", size=11, color=P("muted")),
                            ft.Container(height=6),
                            ft.Text(f"{currency}{net:,.0f}", size=24, color=BLUE, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=0,
                        tight=True,
                    ),
                    pad=12,
                ),
            ),
            ft.Container(
                col={"sm": 6, "md": 3},
                height=116,
                content=_card(
                    ft.Column(
                        [
                            ft.Text("Margin", size=11, color=P("muted")),
                            ft.Container(height=6),
                            ft.Text(f"{margin_pct:.1f}%", size=24, color=AMBER, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=0,
                        tight=True,
                    ),
                    pad=12,
                ),
            ),
        ],
        columns=12,
        run_spacing=8,
        spacing=8,
    )

    def _panel_title(text: str, icon) -> ft.Row:
        return ft.Row(
            [
                ft.Icon(icon, color=PRIMARY, size=18),
                ft.Text(
                    text,
                    size=13,
                    color=P("text"),
                    weight=ft.FontWeight.W_600,
                ),
            ],
            spacing=8,
        )

    def _list_row(lead: ft.Control, title: str, sub: str, trailing: str, tcolor: str):
        return ft.Container(
            content=ft.Row(
                [
                    lead,
                    ft.Column(
                        [
                            ft.Text(
                                title,
                                size=13,
                                color=P("text"),
                                weight=ft.FontWeight.W_500,
                            ),
                            ft.Text(sub, size=11, color=P("muted")),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.Container(
                        width=92,
                        content=ft.Text(
                            trailing,
                            size=13,
                            color=tcolor,
                            weight=ft.FontWeight.W_600,
                            text_align=ft.TextAlign.RIGHT,
                        ),
                    ),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=P("accent"),
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        )

    combined_activity_col = ft.Column(
        [
            _panel_title("Recent activity", ft.Icons.BOLT_OUTLINED),
            ft.Text(
                "Latest sales and expenses.",
                size=10,
                color=P("muted"),
            ),
            ft.Container(height=4),
            ft.Column(
                [
                    _list_row(
                        ft.Container(
                            content=ft.Icon(
                                ft.Icons.SHOPPING_CART_OUTLINED
                                if kind == "sale"
                                else ft.Icons.RECEIPT_LONG_OUTLINED,
                                color=GREEN if kind == "sale" else RED,
                                size=18,
                            ),
                            width=40,
                            height=40,
                            bgcolor=f"{GREEN if kind == 'sale' else RED}14",
                            border_radius=10,
                            alignment=ft.Alignment(0, 0),
                        ),
                        (
                            f"Sale · {a.quantity}× {a.product_name}"
                            if kind == "sale"
                            else f"Expense · {a.title}"
                        ),
                        (
                            a.created_at.strftime("%b %d, %H:%M")
                            if getattr(a, "created_at", None)
                            else "Recently"
                        ),
                        (
                            f"{currency}{a.total_revenue:,.0f}"
                            if kind == "sale"
                            else f"{currency}{a.amount:,.0f}"
                        ),
                        GREEN if kind == "sale" else RED,
                    )
                    for kind, a in activity_items
                ]
                or [
                    ft.Text(
                        "No recent activity yet.",
                        color=P("muted"),
                        size=13,
                    )
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        tight=True,
    )

    low_stock_col = ft.Column(
        [
            _panel_title("Low stock", ft.Icons.WARNING_AMBER_ROUNDED),
            ft.Container(height=4),
            ft.Column(
                [
                    _list_row(
                        ft.Container(
                            content=ft.Icon(
                                ft.Icons.INVENTORY_OUTLINED,
                                color=AMBER,
                                size=18,
                            ),
                            width=40,
                            height=40,
                            bgcolor=f"{AMBER}14",
                            border_radius=10,
                            alignment=ft.Alignment(0, 0),
                        ),
                        p.name,
                        f"On hand {p.stock} · reorder at {p.min_stock}",
                        f"Min {p.min_stock}",
                        AMBER,
                    )
                    for p in low[:5]
                ]
                or [
                    ft.Text(
                        "All products are above minimum stock.",
                        color=P("muted"),
                        size=13,
                    )
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        tight=True,
    )

    inventory_col = ft.Column(
        [
            _panel_title("Top products", ft.Icons.STACKED_LINE_CHART_OUTLINED),
            ft.Container(height=4),
            ft.Column(
                [
                    _list_row(
                        ft.Container(
                            content=ft.Text(
                                str(i + 1),
                                color=P("text"),
                                size=13,
                                weight=ft.FontWeight.BOLD,
                            ),
                            width=40,
                            height=40,
                            bgcolor=f"{BLUE}22",
                            border_radius=10,
                            alignment=ft.Alignment(0, 0),
                        ),
                        p.name,
                        f"{p.stock} units on hand",
                        f"{currency}{p.price:,.0f}",
                        GREEN,
                    )
                    for i, p in enumerate(all_products[:5])
                ]
                or [
                    ft.Text(
                        "Add products in Inventory to see them here.",
                        color=P("muted"),
                        size=13,
                    )
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        tight=True,
    )

    overview_shell = _card(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Text(
                            "Financial snapshot",
                            size=13,
                            color=P("text"),
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Container(expand=True),
                        ft.Text("MTD", size=10, color=P("muted")),
                    ]
                ),
                ft.Container(height=8),
                finance_grid,
            ],
            spacing=0,
            tight=True,
        ),
        pad=16,
        expand=False,
    )

    bottom_row = ft.ResponsiveRow(
        [
            ft.Container(
                col={"sm": 12, "md": 4},
                content=_card(combined_activity_col, pad=16, expand=False),
            ),
            ft.Container(
                col={"sm": 12, "md": 4},
                content=_card(low_stock_col, pad=16, expand=False),
            ),
            ft.Container(
                col={"sm": 12, "md": 4},
                content=_card(inventory_col, pad=16, expand=False),
            ),
        ],
        columns=12,
        spacing=10,
        run_spacing=10,
    )

    allowed_mods: set[str] = set()
    if auth and getattr(auth, "current_user", None):
        allowed_mods = set(auth.current_user.allowed_modules or [])

    dash_quick: list[ft.Control] = []
    if on_navigate:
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
                    "CRM — Partners",
                    icon=ft.Icons.GROUP_OUTLINED,
                    on_click=lambda _: on_navigate("crm", "partners"),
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
        if qrow:
            dash_quick = [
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

    mobile = page is not None and layout_tier(page) == "phone"
    pulse_summary, pulse_alerts = compose_business_pulse(
        revenue=rev,
        net=net,
        margin_pct=margin_pct,
        low_stock_count=len(low),
        sales_count=sales_count,
        expense_count=expense_count,
    )

    def _pulse_details():
        if on_navigate and "accounts" in allowed_mods:
            on_navigate("accounts", "reports")

    def _pulse_action():
        if not on_navigate:
            return
        if low and "inventory" in allowed_mods:
            on_navigate("inventory")
        elif net < 0 and "expenses" in allowed_mods:
            on_navigate("expenses")
        elif "sales" in allowed_mods:
            on_navigate("sales")

    pulse_card = build_business_pulse_card(
        summary=pulse_summary,
        alerts=pulse_alerts,
        primary_color=PRIMARY,
        on_view_details=_pulse_details if "accounts" in allowed_mods else None,
        on_take_action=_pulse_action if on_navigate else None,
        card_bg=P("card"),
        border_color=P("border"),
        text_color=P("text"),
        muted_color=P("muted"),
    )

    if mobile:
        mobile_sections: list[ft.Control] = [
            pulse_card,
            overview_shell,
            _card(combined_activity_col, pad=16),
        ]
        if low:
            mobile_sections.append(_card(low_stock_col, pad=16))
        return ft.Column(
            mobile_sections,
            spacing=10,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

    # tight=True: Column must size to children (Flet default tight=False stretches
    # children in scroll parents and yields a huge empty band).
    return ft.Column(
        [
            page_header(
                "Dashboard",
                "Performance, cash movement, and inventory at a glance.",
            ),
            divider(),
            *dash_quick,
            top_metrics_section,
            overview_shell,
            bottom_row,
        ],
        spacing=10,
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


# ── INVENTORY ─────────────────────────────────────────────────────────────────

def build_inventory(inv: InventoryService, page: ft.Page, currency="$") -> ft.Column:
    f_name  = field("Name",       "e.g. Wireless Mouse")
    f_price = field("Sell Price", "e.g. 29.99",
                    keyboard=ft.KeyboardType.NUMBER)
    f_cost  = field("Cost Price", "e.g. 15.00",
                    keyboard=ft.KeyboardType.NUMBER)
    f_stock = field("Stock",      "e.g. 50",
                    keyboard=ft.KeyboardType.NUMBER)
    f_min   = field("Min Stock",  "e.g. 10",
                    keyboard=ft.KeyboardType.NUMBER)

    err     = ft.Text("", color=P("red"), size=13)
    success = ft.Text("", color=P("green"), size=13)
    list_col = ft.Column(spacing=5)
    editing  = [None]
    inv_list_page = [1]

    xfer_can_request = inv.can_request_inter_workspace_inventory_transfer()
    xfer_can_approve = inv.can_approve_inter_workspace_inventory_transfers()
    xfer_can_view_history = inv.can_view_cross_workspace_transfer_history()
    xfer_show_panel = inv.can_use_inter_workspace_inventory_transfer()
    xfer_dest = (
        inv.list_transfer_destination_workspaces() if xfer_can_request else []
    )
    xfer_err = ft.Text("", color=P("red"), size=12)
    xfer_ok = ft.Text("", color=P("green"), size=12)
    xfer_qty = field("Quantity to send", "1", keyboard=ft.KeyboardType.NUMBER, expand=False, width=160)
    xfer_note = field("Note (optional)", "", expand=True)
    hist_col = ft.Column(spacing=6)
    pending_out_col = ft.Column(spacing=6)
    pending_in_col = ft.Column(spacing=6)

    xfer_dest_dd = themed_dropdown(
        label="Destination workspace",
        value=str(xfer_dest[0]["id"]) if xfer_dest else None,
        options=[
            ft.DropdownOption(key=str(o["id"]), text=o["name"], style=ft.ButtonStyle(color=P("text")))
            for o in xfer_dest
        ],
        color=P("text"),
        text_style=ft.TextStyle(color=P("text")),
        label_style=ft.TextStyle(color=P("label")),
        hint_style=ft.TextStyle(color=P("muted")),
        menu_style=ft.MenuStyle(
            bgcolor=P("surface"),
            side=ft.BorderSide(1, P("border")),
        ),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        expand=True,
        disabled=not xfer_dest or not xfer_can_request,
    )
    xfer_prod_dd = themed_dropdown(
        label="Product",
        value=None,
        options=[],
        color=P("text"),
        text_style=ft.TextStyle(color=P("text")),
        label_style=ft.TextStyle(color=P("label")),
        hint_style=ft.TextStyle(color=P("muted")),
        menu_style=ft.MenuStyle(
            bgcolor=P("surface"),
            side=ft.BorderSide(1, P("border")),
        ),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        expand=True,
        disabled=not xfer_can_request,
    )

    def refresh_xfer_products():
        products = inv.get_all()
        xfer_prod_dd.options = [
            ft.DropdownOption(
                key=str(p.id),
                text=p.name,
                style=ft.ButtonStyle(color=P("text")),
            )
            for p in products
        ]
        if xfer_prod_dd.options:
            xfer_prod_dd.value = xfer_prod_dd.options[0].key
        else:
            xfer_prod_dd.value = None

    def refresh_xfer_history():
        hist_col.controls.clear()
        rows = inv.list_inventory_transfer_history(25)
        if not rows:
            hist_col.controls.append(
                ft.Text("No cross-workspace transfers yet.", color=P("muted"), size=12)
            )
            return
        hist_col.controls.append(
            ft.Row(
                [
                    ft.Text("When", color=P("muted"), size=11, width=120),
                    ft.Text("Direction", color=P("muted"), size=11, width=56),
                    ft.Text("Status", color=P("muted"), size=11, width=72),
                    ft.Text("Counterparty", color=P("muted"), size=11, expand=True),
                    ft.Text("Items", color=P("muted"), size=11, expand=2),
                ],
                spacing=8,
            )
        )
        for r in rows:
            dt = r.get("created_at")
            try:
                dt_s = dt.strftime("%Y-%m-%d %H:%M") if dt else ""
            except Exception:
                dt_s = str(dt or "")
            direction = r.get("direction") or ""
            label = "Out" if direction == "out" else "In"
            st = (r.get("status") or "").strip().title() or "—"
            other = (
                r.get("to_name") or ""
                if direction == "out"
                else r.get("from_name") or ""
            )
            hist_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(dt_s, color=P("text"), size=11, width=120),
                            ft.Text(label, color=P("primary"), size=11, width=56),
                            ft.Text(st, color=P("muted"), size=11, width=72),
                            ft.Text(other, color=P("text"), size=11, expand=True),
                            ft.Text(r.get("summary") or "—", color=P("muted"), size=11, expand=2),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                )
            )

    def refresh_pending_out():
        pending_out_col.controls.clear()
        if not xfer_can_request:
            pending_out_col.controls.append(
                ft.Text("—", color=P("muted"), size=12)
            )
            return
        rows = inv.list_pending_outgoing_inventory_transfers()
        if not rows:
            pending_out_col.controls.append(
                ft.Text("No pending outgoing requests.", color=P("muted"), size=12)
            )
            return
        for r in rows:
            tid = int(r["id"])
            dt = r.get("created_at")
            try:
                dt_s = dt.strftime("%Y-%m-%d %H:%M") if dt else ""
            except Exception:
                dt_s = str(dt or "")

            def _cancel_click(_, transfer_id=tid):
                xfer_err.value = ""
                xfer_ok.value = ""
                try:
                    inv.cancel_inventory_transfer_request(transfer_id)
                    xfer_ok.value = "Request withdrawn."
                    refresh_pending_out()
                    refresh_xfer_history()
                    refresh()
                    page.update()
                except ValueError as ex:
                    xfer_err.value = str(ex)
                    page.update()

            pending_out_col.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(dt_s, color=P("text"), size=11, width=120),
                                    ft.Text(
                                        f"→ {r.get('to_name') or ''}",
                                        color=P("primary"),
                                        size=11,
                                        expand=True,
                                    ),
                                    ft.OutlinedButton(
                                        "Cancel request",
                                        on_click=_cancel_click,
                                        style=ft.ButtonStyle(
                                            side=ft.BorderSide(1, P("border")),
                                            color=P("text"),
                                            shape=ft.RoundedRectangleBorder(radius=8),
                                        ),
                                    ),
                                ],
                                spacing=8,
                            ),
                            ft.Text(r.get("summary") or "—", color=P("muted"), size=11),
                        ],
                        spacing=4,
                    ),
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                )
            )

    def refresh_pending_in():
        pending_in_col.controls.clear()
        if not xfer_can_approve:
            pending_in_col.controls.append(
                ft.Text("—", color=P("muted"), size=12)
            )
            return
        rows = inv.list_pending_incoming_inventory_transfers()
        if not rows:
            pending_in_col.controls.append(
                ft.Text("No pending incoming requests.", color=P("muted"), size=12)
            )
            return
        for r in rows:
            tid = int(r["id"])
            dt = r.get("created_at")
            try:
                dt_s = dt.strftime("%Y-%m-%d %H:%M") if dt else ""
            except Exception:
                dt_s = str(dt or "")

            def _approve_click(_, transfer_id=tid):
                xfer_err.value = ""
                xfer_ok.value = ""
                try:
                    inv.approve_inventory_transfer(transfer_id)
                    xfer_ok.value = "Transfer approved. Stock updated."
                    refresh_pending_in()
                    refresh_pending_out()
                    refresh_xfer_history()
                    refresh()
                    page.update()
                except ValueError as ex:
                    xfer_err.value = str(ex)
                    page.update()

            def _reject_click(_, transfer_id=tid):
                xfer_err.value = ""
                xfer_ok.value = ""
                try:
                    inv.reject_inventory_transfer(transfer_id)
                    xfer_ok.value = "Transfer rejected."
                    refresh_pending_in()
                    refresh_xfer_history()
                    page.update()
                except ValueError as ex:
                    xfer_err.value = str(ex)
                    page.update()

            pending_in_col.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(dt_s, color=P("text"), size=11, width=120),
                                    ft.Text(
                                        f"← {r.get('from_name') or ''}",
                                        color=P("primary"),
                                        size=11,
                                        expand=True,
                                    ),
                                    ft.Button(
                                        "Approve",
                                        on_click=_approve_click,
                                        style=ft.ButtonStyle(
                                            bgcolor=P("green"),
                                            color=P("white"),
                                            shape=ft.RoundedRectangleBorder(radius=8),
                                        ),
                                    ),
                                    ft.OutlinedButton(
                                        "Reject",
                                        on_click=_reject_click,
                                        style=ft.ButtonStyle(
                                            side=ft.BorderSide(1, P("border")),
                                            color=P("text"),
                                            shape=ft.RoundedRectangleBorder(radius=8),
                                        ),
                                    ),
                                ],
                                spacing=8,
                            ),
                            ft.Text(r.get("summary") or "—", color=P("muted"), size=11),
                        ],
                        spacing=4,
                    ),
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                )
            )

    def do_workspace_transfer(_):
        xfer_err.value = ""
        xfer_ok.value = ""
        if not xfer_can_request:
            xfer_err.value = "Only workspace admins or storekeepers can request inventory transfers."
            page.update()
            return
        if not xfer_dest:
            xfer_err.value = "No other registered workspaces are available."
            page.update()
            return
        try:
            to_id = int(xfer_dest_dd.value or 0)
            pid = int(xfer_prod_dd.value or 0)
            qty = int(xfer_qty.value or 0)
        except Exception:
            xfer_err.value = "Select a workspace, product, and a valid quantity."
            page.update()
            return
        if to_id <= 0 or pid <= 0 or qty <= 0:
            xfer_err.value = "Select a workspace, product, and a positive quantity."
            page.update()
            return
        try:
            inv.request_inventory_transfer_to_workspace(
                to_id, [(pid, qty)], (xfer_note.value or "").strip()
            )
            xfer_ok.value = (
                "Request submitted. A manager or admin in the destination workspace must "
                "approve it before stock moves."
            )
            xfer_qty.value = "1"
            xfer_note.value = ""
            refresh_pending_out()
            refresh_xfer_history()
            page.update()
        except ValueError as e:
            xfer_err.value = str(e)
            page.update()

    def refresh(page_num=None):
        if page_num is not None:
            inv_list_page[0] = page_num
        list_col.controls.clear()
        pg = inv.get_page(inv_list_page[0])
        products = pg.items
        if not products and pg.total == 0:
            list_col.controls.append(
                ft.Text("No products yet.", color=P("muted"), size=13))
            return
        list_col.controls.append(
            ft.Container(
                content=ft.Row([
                    ft.Text("Name",      color=P("muted"), size=12, expand=3),
                    ft.Text("Price",     color=P("muted"), size=12, expand=2),
                    ft.Text("Cost",      color=P("muted"), size=12, expand=2),
                    ft.Text("Stock",     color=P("muted"), size=12, expand=2),
                    ft.Text("Actions",   color=P("muted"), size=12, expand=2),
                ], spacing=6),
                bgcolor=P("accent"), border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            )
        )
        for p in products:
            sc = P("amber") if p.is_low_stock else P("text")

            def edit_fn(prod):
                def fn(_):
                    editing[0]    = prod.id
                    f_name.value  = prod.name
                    f_price.value = str(prod.price)
                    f_cost.value  = str(prod.cost_price)
                    f_stock.value = str(prod.stock)
                    f_min.value   = str(prod.min_stock)
                    success.value = f"Editing: {prod.name}"
                    err.value     = ""
                    page.update()
                return fn

            def del_fn(pid, pname):
                def fn(_):
                    try:
                        inv.delete_product(pid)
                        success.value = f"'{pname}' deleted."
                        err.value     = ""
                        refresh()
                        page.update()
                    except ValueError as e:
                        err.value = str(e)
                        page.update()
                return fn

            list_col.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Text(p.name, color=P("text"),
                                size=13, expand=3),
                        ft.Text(f"{currency}{p.price:.2f}", color=P("green"),
                                size=13, expand=2),
                        ft.Text(f"{currency}{p.cost_price:.2f}", color=P("muted"),
                                size=13, expand=2),
                        ft.Text(str(p.stock), color=sc,
                                size=13, expand=2),
                        ft.Row([
                            ft.IconButton(
                                ft.Icons.EDIT_OUTLINED,
                                icon_color=P("amber"), icon_size=17,
                                on_click=edit_fn(p),
                            ),
                            ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                icon_color=P("red"), icon_size=17,
                                on_click=del_fn(p.id, p.name),
                            ),
                        ], expand=2, spacing=0),
                    ], spacing=6),
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                )
            )
        if pg.total_pages > 1:
            list_col.controls.append(
                pagination_row(pg, on_page=lambda p: (refresh(p), page.update()))
            )
        refresh_xfer_products()
        refresh_pending_out()
        refresh_pending_in()
        refresh_xfer_history()

    def clear():
        editing[0] = None
        for f in (f_name, f_price, f_cost, f_stock, f_min):
            f.value = ""
        err.value = success.value = ""

    def save(_):
        err.value = success.value = ""
        try:
            name  = f_name.value or ""
            price = float(f_price.value or 0)
            cost  = float(f_cost.value or 0)
            stock = int(f_stock.value or 0)
            mn    = int(f_min.value or 0)
        except ValueError:
            err.value = "Please fill all fields with valid numbers."
            page.update()
            return
        try:
            if editing[0] is None:
                p = inv.add_product(name, price, cost, stock, mn)
                success.value = f"✓ '{p.name}' added."
            else:
                p = inv.update_product(
                    editing[0], name=name, price=price,
                    cost_price=cost, stock=stock, min_stock=mn)
                success.value = f"✓ '{p.name}' updated."
            clear()
            refresh()
            page.update()
        except ValueError as e:
            err.value = str(e)
            page.update()

    refresh()

    xfer_hint = ft.Text(
        (
            "Admins and storekeepers can submit transfer requests to another registered workspace. "
            "Stock moves only after a manager or admin in the destination workspace approves. "
            "Matching products are created on receipt if they do not already exist."
            if xfer_can_request
            else (
                "Approve or reject incoming transfer requests below (manager or destination admin). "
                "Sending workspace admins/storekeepers submit requests."
                if xfer_can_approve
                else "Cross-workspace transfers: sending admins/storekeepers request; destination manager or admin approves."
            )
        ),
        color=P("muted"),
        size=11,
    )

    xfer_req_section = ft.Column(
        [
            ft.Row([xfer_dest_dd, xfer_prod_dd], spacing=10),
            ft.Row(
                [
                    xfer_qty,
                    xfer_note,
                    ft.Button(
                        "Submit transfer request",
                        icon=ft.Icons.SEND_OUTLINED,
                        on_click=do_workspace_transfer,
                        style=ft.ButtonStyle(
                            bgcolor=P("primary"),
                            color=P("white"),
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                        disabled=not (xfer_can_request and xfer_dest),
                    ),
                ],
                spacing=10,
            ),
        ],
        spacing=10,
        visible=xfer_can_request,
    )
    xfer_pending_out_section = ft.Column(
        [
            ft.Text(
                "Pending outgoing (awaiting destination manager or admin)",
                color=P("text"),
                size=12,
                weight=ft.FontWeight.W_600,
            ),
            pending_out_col,
        ],
        spacing=8,
        visible=xfer_can_request,
    )
    xfer_pending_in_section = ft.Column(
        [
            ft.Text(
                "Pending incoming — manager or admin approval",
                color=P("text"),
                size=12,
                weight=ft.FontWeight.W_600,
            ),
            pending_in_col,
        ],
        spacing=8,
        visible=xfer_can_approve,
    )
    xfer_hist_section = ft.Column(
        [
            ft.Text(
                "Recent transfers (this workspace)",
                color=P("text"),
                size=12,
                weight=ft.FontWeight.W_600,
            ),
            hist_col,
        ],
        spacing=8,
        visible=xfer_can_view_history,
    )

    xfer_panel = ft.Container(
        content=ft.Column(
            [
                xfer_hint,
                xfer_req_section,
                xfer_pending_out_section,
                xfer_pending_in_section,
                ft.Row([xfer_err, xfer_ok], spacing=10),
                xfer_hist_section,
            ],
            spacing=12,
        ),
        bgcolor=P("surface"),
        border=ft.Border.all(1, P("border")),
        border_radius=12,
        padding=ft.Padding.all(14),
        visible=xfer_show_panel,
    )

    return ft.Column([
        section_title("Inventory"),
        ft.Divider(color=P("accent")),
        ft.Container(
            content=ft.Column([
                ft.Text("Add / Edit Product", color=P("text"), size=13,
                        weight=ft.FontWeight.BOLD),
                ft.Row([f_name, f_price, f_cost], spacing=10),
                ft.Row([f_stock, f_min], spacing=10),
                ft.Row([
                    ft.Button(
                        "Save",
                        icon=ft.Icons.SAVE_OUTLINED,
                        on_click=save,
                        style=ft.ButtonStyle(
                            bgcolor=P("green"), color=P("on_accent"),
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                    ),
                    ft.OutlinedButton(
                        "Cancel",
                        on_click=lambda _: (clear(), page.update()),
                        style=ft.ButtonStyle(
                            side=ft.BorderSide(1, P("muted")),
                            color=P("muted"),
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                    ),
                    err, success,
                ], spacing=10),
            ], spacing=10),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=12,
            padding=ft.Padding.all(14),
        ),
        *(
            [
                ft.Divider(color=P("accent")),
                ft.Text(
                    "Cross-workspace inventory transfer",
                    color=P("text"),
                    size=13,
                    weight=ft.FontWeight.BOLD,
                ),
                xfer_panel,
            ]
            if xfer_show_panel
            else []
        ),
        ft.Divider(color=P("accent")),
        ft.Text("All Products", color=P("text"), size=13,
                weight=ft.FontWeight.BOLD),
        list_col,
    ], spacing=14, tight=True, expand=False)


# ── SALES ─────────────────────────────────────────────────────────────────────

def build_sales(
    sales: SalesService,
                inv: InventoryService,
                user_svc: UserManagementService,
                auth: AuthService,
    inv_svc: InvoiceService,
                page: ft.Page,
    currency="$",
    *,
    on_navigate: Callable[..., None] | None = None,
) -> ft.Column:
    current_user = auth.current_user
    current_profile = auth.current_profile
    role = str(getattr(current_user, "role", "") or "").strip().lower()
    business_type = str(getattr(current_profile, "business_type", "") or "").strip().lower()
    is_restaurant_context = "restaurant" in business_type
    is_restaurant_cashier = role in {"restaurant_cashier", "admin", "manager"} and is_restaurant_context

    allowed_mods = set(getattr(current_user, "allowed_modules", []) or [])

    def _sales_quick_links() -> list[ft.Control]:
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
                    "CRM — Activities",
                    icon=ft.Icons.EVENT_NOTE_OUTLINED,
                    on_click=lambda _: on_navigate("crm", "activities"),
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
            ft.Divider(color=P("accent")),
        ]

    def _restaurant_store_path() -> str:
        oid = getattr(auth, "organization_id", None) or 0
        os.makedirs("uploads", exist_ok=True)
        return os.path.join("uploads", f"restaurant_ops_org_{oid}.json")

    def _load_restaurant_store() -> dict:
        path = _restaurant_store_path()
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return raw if isinstance(raw, dict) else {}
        except Exception:
            return {}

    def _save_restaurant_store(store: dict) -> None:
        with open(_restaurant_store_path(), "w", encoding="utf-8") as f:
            json.dump(store, f, indent=2)

    def _to_int(v, default=0) -> int:
        try:
            return int(v)
        except Exception:
            return default

    def _to_float(v, default=0.0) -> float:
        try:
            return float(v)
        except Exception:
            return default

    def _pending_settlement_count() -> int:
        store = _load_restaurant_store()
        rows = store.get("settlement_tickets", []) if isinstance(store, dict) else []
        return len([x for x in rows if str(x.get("status") or "") == "pending"])

    products = inv.get_all()
    prod_dd  = themed_dropdown(
        label="Select Product",
        options=[
            ft.DropdownOption(
                key=str(p.id),
                text=p.name,
                style=ft.ButtonStyle(color=P("text")),
            )
            for p in products
        ],
        color=P("text"),
        text_style=ft.TextStyle(color=P("text")),
        label_style=ft.TextStyle(color=P("label")),
        hint_style=ft.TextStyle(color=P("muted")),
        menu_style=ft.MenuStyle(
            bgcolor=P("surface"),
            side=ft.BorderSide(1, P("border")),
        ),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        expand=True,
    )
    f_qty    = field("Quantity", "e.g. 3",
                     keyboard=ft.KeyboardType.NUMBER)
    f_price  = field("Unit Price (optional)",
                     "Leave blank for product price",
                     keyboard=ft.KeyboardType.NUMBER)
    stock_info = ft.Text("", color=P("muted"), size=12)
    err        = ft.Text("", color=P("red"), size=13)
    success    = ft.Text("", color=P("green"), size=13)
    list_col   = ft.Column(spacing=5)
    sales_list_page = [1]

    def on_prod_change(_):
        if prod_dd.value:
            try:
                p = inv.get_by_id(int(prod_dd.value))
                stock_info.value = (
                    f"Stock: {p.stock}  |  "
                    f"Price: {currency}{p.price:.2f}  |  "
                    f"Cost: {currency}{p.cost_price:.2f}"
                )
                stock_info.color = P("amber") if p.is_low_stock else P("muted")
            except Exception:
                stock_info.value = ""
            page.update()

    prod_dd.on_select = on_prod_change

    def refresh(page_num=None):
        if page_num is not None:
            sales_list_page[0] = page_num
        list_col.controls.clear()
        pg = sales.get_page(sales_list_page[0])
        all_sales = pg.items
        if not all_sales and pg.total == 0:
            list_col.controls.append(
                ft.Text("No sales yet.", color=P("muted"), size=13))
            return
        list_col.controls.append(
            ft.Container(
                content=ft.Row([
                    ft.Text("Product",  color=P("muted"), size=12, expand=3),
                    ft.Text("Qty",      color=P("muted"), size=12, expand=1),
                    ft.Text("Revenue",  color=P("muted"), size=12, expand=2),
                    ft.Text("Profit",   color=P("muted"), size=12, expand=2),
                    ft.Text("Date",     color=P("muted"), size=12, expand=3),
                ], spacing=6),
                bgcolor=P("accent"), border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            )
        )
        for s in all_sales:
            list_col.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Text(s.product_name, color=P("text"),
                                size=13, expand=3),
                        ft.Text(str(s.quantity), color=P("muted"),
                                size=13, expand=1),
                        ft.Text(f"{currency}{s.total_revenue:.2f}",
                                color=P("green"), size=13, expand=2),
                        ft.Text(f"{currency}{s.profit:.2f}",
                                color=P("green") if s.profit >= 0 else P("red"),
                                size=13, expand=2),
                        ft.Text(
                            s.created_at.strftime("%b %d, %H:%M"),
                            color=P("muted"), size=12, expand=3),
                    ], spacing=6),
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                )
            )
        if pg.total_pages > 1:
            list_col.controls.append(
                pagination_row(pg, on_page=lambda p: (refresh(p), page.update()))
            )

    def record(_):
        err.value = success.value = ""
        if not prod_dd.value:
            err.value = "Please select a product."
            page.update()
            return
        try:
            qty = int(f_qty.value or 0)
        except ValueError:
            err.value = "Enter a valid quantity."
            page.update()
            return
        up = None
        if f_price.value and f_price.value.strip():
            try:
                up = float(f_price.value)
            except ValueError:
                err.value = "Enter a valid price."
                page.update()
                return
        try:
            current_user = auth.current_user
            if not current_user:
                err.value = "User not logged in."
                page.update()
                return
            result = sales.create_sale(int(prod_dd.value), qty, up, current_user.id, user_svc)
            if isinstance(result, Sale):
                success.value = (
                    f"✓ Sale recorded — "
                    f"Revenue: {currency}{result.total_revenue:.2f}  "
                    f"Profit: {currency}{result.profit:.2f}"
                )
            else:
                # It's a discount request
                success.value = "✓ Discount request submitted for approval."
            prod_dd.value   = None
            f_qty.value     = ""
            f_price.value   = ""
            stock_info.value = ""
            prod_dd.options = [
                ft.DropdownOption(
                    key=str(p.id),
                    text=p.name,
                    style=ft.ButtonStyle(color=P("text")),
                )
                for p in inv.get_all()
            ]
            refresh()
            page.update()
        except ValueError as e:
            err.value = str(e)
            page.update()

    refresh()

    if is_restaurant_cashier:
        cashier_err = ft.Text("", color=P("red"), size=12)
        cashier_ok = ft.Text("", color=P("green"), size=12)
        pending_col = ft.Column(spacing=6)
        filter_state = {"value": "pending"}

        def _resolve_inventory_product_id(tk: dict, served_items: list[dict], inv_products: list) -> int | None:
            target_id = _to_int(tk.get("product_id"), 0)
            served = next((x for x in served_items if _to_int(x.get("id"), 0) == target_id), None)
            linked = _to_int((served or {}).get("inventory_product_id"), 0)
            if linked > 0:
                return linked
            t_name = str(tk.get("product_name") or "").strip().lower()
            for p in inv_products:
                pid = _to_int(getattr(p, "id", 0), 0)
                p_name = str(getattr(p, "name", "") or "").strip().lower()
                if pid and p_name == t_name:
                    return pid
            return None

        def _ensure_restaurant_product_for_sale(tk: dict, inv_products: list) -> int | None:
            """
            Restaurant-only fallback: if a served item is not linked to Inventory,
            create/find a matching product so sales can still be posted from Restaurant Ops.
            """
            product_name = str(tk.get("product_name") or tk.get("title") or "Restaurant Item").strip()
            if not product_name:
                return None
            match = next(
                (
                    p for p in inv_products
                    if str(getattr(p, "name", "") or "").strip().lower() == product_name.lower()
                ),
                None,
            )
            if match:
                return _to_int(getattr(match, "id", 0), 0) or None
            unit_price = _to_float(tk.get("unit_price"), 0.0)
            try:
                created = inv.add_product(
                    name=product_name,
                    price=max(unit_price, 0.01),
                    cost_price=0.0,
                    stock=100000,
                    min_stock=0,
                )
                return _to_int(getattr(created, "id", 0), 0) or None
            except Exception:
                # If another process created it concurrently, try one more lookup.
                refreshed = inv.get_all()
                match2 = next(
                    (
                        p for p in refreshed
                        if str(getattr(p, "name", "") or "").strip().lower() == product_name.lower()
                    ),
                    None,
                )
                return _to_int(getattr(match2, "id", 0), 0) or None

        def _approve_payment_ticket(ticket_id: str):
            def fn(_):
                cashier_err.value = ""
                cashier_ok.value = ""
                try:
                    store = _load_restaurant_store()
                    settlement_rows = store.get("settlement_tickets", [])
                    st = next(
                        (
                            x for x in settlement_rows
                            if str(x.get("id") or "") == str(ticket_id)
                            and str(x.get("status") or "") == "pending"
                        ),
                        None,
                    )
                    if not st:
                        raise ValueError("Payment ticket not found or already approved.")
                    table_id = str(st.get("table_id") or "")
                    if not table_id:
                        raise ValueError("Payment ticket has no table.")

                    tickets = store.get("tickets", [])
                    table_tickets = [
                        t for t in tickets
                        if str(t.get("table_id") or "") == table_id and str(t.get("status") or "") in ("ready", "served")
                    ]
                    if not table_tickets:
                        raise ValueError("No ready/served tickets for this table.")

                    inv_products = inv.get_all()
                    served_items = store.get("served_items", [])
                    posted = 0
                    skipped = 0
                    skipped_items = []
                    for tk in table_tickets:
                        if tk.get("sale_id"):
                            continue
                        inv_pid = _resolve_inventory_product_id(tk, served_items, inv_products)
                        qty = _to_float(tk.get("quantity"), 0.0)
                        if not inv_pid:
                            inv_pid = _ensure_restaurant_product_for_sale(tk, inv_products)
                            if inv_pid:
                                inv_products = inv.get_all()
                        if not inv_pid or qty <= 0:
                            skipped += 1
                            skipped_items.append(str(tk.get("product_name") or tk.get("title") or "Item"))
                            continue
                        sale_row = sales.create_sale(
                            inv_pid,
                            qty,
                            unit_price=_to_float(tk.get("unit_price"), 0.0) or None,
                            created_by=getattr(current_user, "id", None),
                        )
                        tk["sale_id"] = getattr(sale_row, "id", None)
                        posted += 1
                    if posted <= 0:
                        missing = ", ".join(skipped_items[:4]) if skipped_items else "ticket items"
                        raise ValueError(
                            "No sales were posted. Link served items to Inventory products and ensure stock is available. "
                            f"Affected: {missing}."
                        )

                    inv_map = store.setdefault("invoice_by_table", {})
                    inv_id = inv_map.get(table_id)
                    inv_row = None
                    if inv_id:
                        try:
                            inv_latest = inv_svc.get_by_id(int(inv_id))
                            if getattr(inv_latest, "status", "") == "Draft":
                                inv_row = inv_latest
                        except Exception:
                            inv_row = None
                    if inv_row is None:
                        table_name = next(
                            (t.get("name", "Table") for t in store.get("tables", []) if str(t.get("id") or "") == table_id),
                            "Table",
                        )
                        inv_row = inv_svc.create_invoice(
                            customer_name=f"Walk-in ({table_name})",
                            customer_email="",
                            customer_address="Restaurant floor",
                            vat_percent=16.0,
                            notes=f"Restaurant cashier settlement for {table_name}",
                            created_by=getattr(current_user, "id", None),
                        )
                        inv_map[table_id] = inv_row.id

                    for tk in table_tickets:
                        if tk.get("invoiced"):
                            continue
                        inv_svc.add_line(
                            inv_row.id,
                            0,
                            tk.get("product_name") or "Menu Item",
                            _to_float(tk.get("quantity"), 1.0),
                            _to_float(tk.get("unit_price"), 0.0),
                            f'POS {tk.get("token", "KOT")} • {tk.get("note", "")}',
                        )
                        tk["invoiced"] = True
                        tk["invoice_id"] = inv_row.id

                    inv_latest = inv_svc.get_by_id(inv_row.id)
                    if getattr(inv_latest, "status", "") == "Draft":
                        inv_latest = inv_svc.confirm(inv_latest.id)
                    if getattr(inv_latest, "status", "") == "Confirmed":
                        inv_latest = inv_svc.mark_paid(inv_latest.id)

                    store["tickets"] = [t for t in tickets if str(t.get("table_id") or "") != table_id]
                    inv_map.pop(table_id, None)
                    for tb in store.get("tables", []):
                        if str(tb.get("id") or "") == table_id:
                            tb["status"] = "cleaning"
                            tb["updated_at"] = datetime.now().isoformat()
                            break
                    for x in settlement_rows:
                        if str(x.get("id") or "") == str(ticket_id):
                            x["status"] = "approved"
                            x["handoff_stage"] = "approved_by_cashier"
                            x["approved_at"] = datetime.now().isoformat()
                            x["approved_by"] = getattr(current_user, "id", None)
                            x["invoice_number"] = getattr(inv_latest, "invoice_number", "")
                            x["invoice_status"] = getattr(inv_latest, "status", "")
                            break
                    _save_restaurant_store(store)
                    cashier_ok.value = (
                        f"Approved {ticket_id}. Invoice {getattr(inv_latest, 'invoice_number', '')} marked "
                        f"{getattr(inv_latest, 'status', 'Paid')}. Sales posted: {posted}"
                        + (f", skipped: {skipped}." if skipped else ".")
                    )
                    refresh()
                    refresh_cashier_pending()
                    page.update()
                except Exception as e:
                    cashier_err.value = str(e)
                    page.update()
            return fn

        def refresh_cashier_pending():
            pending_col.controls.clear()
            store = _load_restaurant_store()
            all_rows = list(store.get("settlement_tickets", []))
            if filter_state["value"] == "pending":
                rows = [x for x in all_rows if str(x.get("status") or "") == "pending"]
            elif filter_state["value"] == "approved":
                rows = [x for x in all_rows if str(x.get("status") or "") == "approved"]
            else:
                rows = all_rows
            if not rows:
                pending_col.controls.append(
                    ft.Container(
                        content=ft.Text("No tickets for selected filter.", color=P("muted"), size=12),
                        bgcolor=P("accent"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    )
                )
                return
            for st in rows:
                created_at = str(st.get("created_at") or "").replace("T", " ")[:19]
                method = str(st.get("payment_method") or "cash").title()
                is_pending = str(st.get("status") or "") == "pending"
                pending_col.controls.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text(
                                            f'{st.get("id","ST")} • {st.get("table_name","Table")}',
                                            color=P("text"),
                                            size=12,
                                            weight=ft.FontWeight.W_600,
                                        ),
                                        ft.Text(
                                            f'Subtotal {_to_float(st.get("subtotal"), 0.0):,.2f}  |  VAT {_to_float(st.get("vat_amount"), 0.0):,.2f}  |  Total {_to_float(st.get("total"), 0.0):,.2f}',
                                            color=P("muted"),
                                            size=10,
                                        ),
                                        ft.Text(
                                            f"Method: {method} • Sent: {created_at or '-'}",
                                            color=P("muted"),
                                            size=10,
                                        ),
                                        ft.Container(
                                            content=ft.Text(
                                                "Awaiting Cashier Approval" if is_pending else "Approved by Cashier",
                                                color=P("white"),
                                                size=9,
                                                weight=ft.FontWeight.BOLD,
                                            ),
                                            bgcolor=BLUE if is_pending else GREEN,
                                            border_radius=10,
                                            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                        ),
                                    ],
                                    spacing=4,
                                    expand=4,
                                ),
                                ft.Button(
                                    "Approve Paid Order",
                                    icon=ft.Icons.VERIFIED_OUTLINED,
                                    on_click=_approve_payment_ticket(str(st.get("id") or "")),
                                    disabled=not is_pending,
                                    height=38,
                                    style=ft.ButtonStyle(
                                        bgcolor=GREEN if is_pending else P("accent"),
                                        color=P("white"),
                                        shape=ft.RoundedRectangleBorder(radius=10),
                                        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                                    ),
                                ),
                            ],
                            spacing=12,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=12,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                    )
                )

        all_sales = sales.get_all()
        today = datetime.now().date()
        today_sales = [s for s in all_sales if getattr(s, "created_at", None) and s.created_at.date() == today]
        todays_revenue = round(sum(float(s.total_revenue) for s in today_sales), 2)
        pending_settlement = _pending_settlement_count()
        store = _load_restaurant_store()
        approved_today = len(
            [
                x for x in store.get("settlement_tickets", [])
                if str(x.get("status") or "") == "approved"
                and str(x.get("approved_at") or "").startswith(str(today))
            ]
        )

        # Tiny revenue sparkline (last 7 days)
        spark_path = _sales_spark_svg_path(all_sales, today)

        refresh_cashier_pending()
        def _kpi_card(title: str, value: str, value_color: str, icon_name: str) -> ft.Container:
            return card(
                ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(icon_name, color=P("white"), size=14),
                            bgcolor=P("primary"),
                            border_radius=20,
                            padding=ft.Padding.all(8),
                        ),
                        ft.Column(
                            [
                                ft.Text(title, color=P("muted"), size=11),
                                ft.Text(value, color=value_color, size=16, weight=ft.FontWeight.W_600),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=12,
            )

        kpi_row = ft.ResponsiveRow(
            [
                ft.Container(
                    col={"sm": 6, "md": 4},
                    content=_kpi_card("Posted Sales Today", str(len(today_sales)), P("text"), ft.Icons.POINT_OF_SALE_OUTLINED),
                ),
                ft.Container(
                    col={"sm": 6, "md": 4},
                    content=_kpi_card("Revenue Today", f"{currency}{todays_revenue:,.2f}", GREEN, ft.Icons.TRENDING_UP_OUTLINED),
                ),
                ft.Container(
                    col={"sm": 6, "md": 4},
                    content=_kpi_card(
                        "Pending Approvals",
                        str(pending_settlement),
                        AMBER if pending_settlement else GREEN,
                        ft.Icons.PENDING_ACTIONS_OUTLINED,
                    ),
                ),
                ft.Container(
                    col={"sm": 6, "md": 4},
                    content=_kpi_card(
                        "Approved Today",
                        str(approved_today),
                        GREEN,
                        ft.Icons.CHECK_CIRCLE_OUTLINE,
                    ),
                ),
            ],
            spacing=10,
            run_spacing=10,
        )
        def _filter_btn(label: str, key: str) -> ft.Control:
            active = filter_state["value"] == key
            return ft.Button(
                label,
                height=34,
                on_click=lambda _: (_set_filter(key)),
                style=ft.ButtonStyle(
                    bgcolor=PRIMARY if active else P("accent"),
                    color=P("white") if active else P("text"),
                    shape=ft.RoundedRectangleBorder(radius=18),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                ),
            )

        def _set_filter(key: str):
            filter_state["value"] = key
            filter_row.controls = [
                _filter_btn("Pending", "pending"),
                _filter_btn("Approved", "approved"),
                _filter_btn("All", "all"),
            ]
            refresh_cashier_pending()
            page.update()

        filter_row = ft.Row(
            [
                _filter_btn("Pending", "pending"),
                _filter_btn("Approved", "approved"),
                _filter_btn("All", "all"),
            ],
            spacing=8,
        )
        return ft.Column([
            section_title("Sales"),
            ft.Divider(color=P("accent")),
            *_sales_quick_links(),
            ft.Container(
                content=ft.Column([
                    ft.Text("Restaurant Cashier Desk", color=P("text"), size=14, weight=ft.FontWeight.BOLD),
                    ft.Text(
                        "Approve paid tickets here to post sales, settle invoices, and close table tabs.",
                        color=P("muted"),
                        size=12,
                    ),
                    ft.Row(
                        [
                            ft.Text("7-day Sales Trend", color=P("muted"), size=11),
                            ft.Container(
                                content=ft.Image(
                                    src=f"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='120' height='30'><path d='{spark_path}' fill='none' stroke='%236366F1' stroke-width='2'/></svg>",
                                    width=120,
                                    height=30,
                                    fit="contain",
                                ),
                                border=ft.Border.all(1, P("border")),
                                border_radius=8,
                                padding=ft.Padding.symmetric(horizontal=6, vertical=3),
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    kpi_row,
                    cashier_err,
                    cashier_ok,
                ], spacing=8),
                bgcolor=P("surface"),
                border=ft.Border.all(1, P("border")),
                border_radius=12,
                padding=ft.Padding.all(14),
            ),
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Pending Payment Tickets", color=P("text"), size=13, weight=ft.FontWeight.BOLD),
                        ft.Text("Review totals and approve only confirmed customer payments.", color=P("muted"), size=11),
                        filter_row,
                        pending_col,
                    ],
                    spacing=8,
                ),
                bgcolor=P("surface"),
                border=ft.Border.all(1, P("border")),
                border_radius=12,
                padding=ft.Padding.all(14),
            ),
            ft.Divider(color=P("accent")),
            ft.Text("Sales History (Restaurant)", color=P("text"), size=13, weight=ft.FontWeight.BOLD),
            list_col,
        ], spacing=14, tight=True, expand=False)

    return ft.Column([
        section_title("Sales"),
        ft.Divider(color=P("accent")),
        *_sales_quick_links(),
        ft.Container(
            content=ft.Column([
                ft.Text("Record a Sale", color=P("text"), size=13,
                        weight=ft.FontWeight.BOLD),
                prod_dd,
                stock_info,
                ft.Row([f_qty, f_price], spacing=10),
                ft.Row([
                    ft.Button(
                        "Record Sale",
                        icon=ft.Icons.POINT_OF_SALE_OUTLINED,
                        on_click=record,
                        style=ft.ButtonStyle(
                            bgcolor=P("green"), color=P("on_accent"),
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                    ),
                    err, success,
                ], spacing=10),
            ], spacing=10),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=12,
            padding=ft.Padding.all(14),
        ),
        ft.Divider(color=P("accent")),
        ft.Text("Sales History", color=P("text"), size=13,
                weight=ft.FontWeight.BOLD),
        list_col,
    ], spacing=14, tight=True, expand=False)


# ── EXPENSES ──────────────────────────────────────────────────────────────────

def build_expenses(exp: ExpenseService, auth: AuthService,
                   page: ft.Page, currency="$") -> ft.Column:
    f_title = field("Title", "e.g. Monthly Rent")
    f_amount = field("Amount", "e.g. 500",
                     keyboard=ft.KeyboardType.NUMBER)
    cat_dd = themed_dropdown(
        label="Category",
        options=[
            ft.DropdownOption(
                key=c,
                text=c,
                style=ft.ButtonStyle(color=P("text")),
            )
            for c in exp.categories()
        ],
        color=P("text"),
        text_style=ft.TextStyle(color=P("text")),
        label_style=ft.TextStyle(color=P("label")),
        menu_style=ft.MenuStyle(
            bgcolor=P("surface"),
            side=ft.BorderSide(1, P("border")),
        ),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        expand=True,
    )
    err      = ft.Text("", color=P("red"), size=13)
    success  = ft.Text("", color=P("green"), size=13)
    total_t  = ft.Text("", color=P("red"), size=14,
                        weight=ft.FontWeight.BOLD)
    list_col = ft.Column(spacing=5)
    exp_page = [1]

    def refresh(page_num=None):
        if page_num is not None:
            exp_page[0] = page_num
        list_col.controls.clear()
        total_t.value = f"Total: {currency}{exp.total():,.2f}"
        pg = exp.get_page(exp_page[0])
        all_exp = pg.items
        if not all_exp and pg.total == 0:
            list_col.controls.append(
                ft.Text("No expenses yet.", color=P("muted"), size=13))
            return
        list_col.controls.append(
            ft.Container(
                content=ft.Row([
                    ft.Text("Title",    color=P("muted"), size=12, expand=4),
                    ft.Text("Category", color=P("muted"), size=12, expand=3),
                    ft.Text("Amount",   color=P("muted"), size=12, expand=2),
                    ft.Text("Date",     color=P("muted"), size=12, expand=3),
                    ft.Text("",         color=P("muted"), size=12, expand=1),
                ], spacing=6),
                bgcolor=P("accent"), border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            )
        )
        for e in all_exp:
            def del_fn(eid, etitle):
                def fn(_):
                    try:
                        exp.delete_expense(eid)
                        success.value = f"'{etitle}' deleted."
                        err.value     = ""
                        refresh()
                        page.update()
                    except ValueError as ex:
                        err.value = str(ex)
                        page.update()
                return fn

            list_col.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Text(e.title, color=P("text"),
                                size=13, expand=4),
                        ft.Text(e.category, color=P("amber"),
                                size=12, expand=3),
                        ft.Text(f"{currency}{e.amount:,.2f}", color=P("red"),
                                size=13, expand=2),
                        ft.Text(
                            e.created_at.strftime("%b %d, %H:%M"),
                            color=P("muted"), size=12, expand=3),
                        ft.IconButton(
                            ft.Icons.DELETE_OUTLINE,
                            icon_color=P("red"), icon_size=17,
                            on_click=del_fn(e.id, e.title),
                            expand=1,
                        ),
                    ], spacing=6),
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                )
            )
        if pg.total_pages > 1:
            list_col.controls.append(
                pagination_row(pg, on_page=lambda p: (refresh(p), page.update()))
            )

    def add(_):
        err.value = success.value = ""
        title = f_title.value or ""
        cat   = cat_dd.value
        if not title.strip():
            err.value = "Title is required."
            page.update()
            return
        if not cat:
            err.value = "Please select a category."
            page.update()
            return
        try:
            amount = float(f_amount.value or 0)
        except ValueError:
            err.value = "Enter a valid amount."
            page.update()
            return
        try:
            current_user = auth.current_user
            e = exp.add_expense(
                title, amount, cat,
                created_by=current_user.id if current_user else None,
                user_role=current_user.role if current_user else None,
                currency_symbol=currency,
            )
            success.value = (
                f"✓ '{e.title}' — {currency}{e.amount:.2f} recorded."
            )
            f_title.value  = ""
            f_amount.value = ""
            cat_dd.value   = None
            refresh()
            page.update()
        except ValueError as ex:
            err.value = str(ex)
            page.update()

    refresh()

    return ft.Column([
        section_title("Expenses"),
        ft.Divider(color=P("accent")),
        ft.Container(
            content=ft.Column([
                ft.Text("Add Expense", color=P("text"), size=13,
                        weight=ft.FontWeight.BOLD),
                ft.Row([f_title, f_amount, cat_dd], spacing=10),
                ft.Row([
                    ft.Button(
                        "Add Expense",
                        icon=ft.Icons.ADD_CIRCLE_OUTLINE,
                        on_click=add,
                        style=ft.ButtonStyle(
                            bgcolor=P("red"), color=P("white"),
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                    ),
                    err, success,
                ], spacing=10),
            ], spacing=10),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=12,
            padding=ft.Padding.all(14),
        ),
        ft.Divider(color=P("accent")),
        ft.Row([
            ft.Text("Expense History", color=P("text"), size=13,
                    weight=ft.FontWeight.BOLD),
            total_t,
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        list_col,
    ], spacing=14, tight=True, expand=False)
