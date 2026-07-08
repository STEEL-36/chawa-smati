"""KiliMax-style mobile shell: bottom tabs, quick actions, business pulse."""

from __future__ import annotations

from typing import Callable

import flet as ft  # type: ignore

from ui.theme import P, card, RADIUS_MD

# Primary phone tabs (filtered by role access). "__more__" opens the full drawer.
MOBILE_TAB_DEFS: list[tuple[str, str, str, str]] = [
    ("dashboard", "Home", ft.Icons.HOME_OUTLINED, ft.Icons.HOME),
    ("sales", "Sales", ft.Icons.POINT_OF_SALE_OUTLINED, ft.Icons.POINT_OF_SALE),
    ("inventory", "Inventory", ft.Icons.INVENTORY_2_OUTLINED, ft.Icons.INVENTORY_2),
    ("__more__", "More", ft.Icons.APPS_OUTLINED, ft.Icons.APPS),
]


def mobile_tabs_for_keys(nav_keys: list[str]) -> list[tuple[str, str, str, str]]:
    """Return bottom-nav tab definitions the user can access."""
    tabs: list[tuple[str, str, str, str]] = []
    for key, label, icon, selected_icon in MOBILE_TAB_DEFS:
        if key == "__more__":
            continue
        if key in nav_keys:
            tabs.append((key, label, icon, selected_icon))
    # Always end with More (drawer). NavigationBar needs at least two destinations.
    tabs.append(MOBILE_TAB_DEFS[-1])
    if len(tabs) < 2:
        if nav_keys:
            fk = nav_keys[0]
            label = fk.replace("_", " ").title()
            tabs.insert(0, (fk, label, ft.Icons.APPS_OUTLINED, ft.Icons.APPS))
        else:
            tabs.insert(0, MOBILE_TAB_DEFS[0])
    return tabs


def bottom_nav_index(tabs: list[tuple[str, str, str, str]], active_key: str) -> int:
    return bottom_nav_index_from_keys([t[0] for t in tabs], active_key)


def bottom_nav_index_from_keys(tab_keys: list[str], active_key: str) -> int:
    if active_key in tab_keys:
        return tab_keys.index(active_key)
    if "__more__" in tab_keys:
        return tab_keys.index("__more__")
    return 0


def build_bottom_navigation_bar(
    *,
    nav_keys: list[str],
    get_active_key: Callable[[], str],
    on_select: Callable[[str], None],
    on_more: Callable[[], None],
    bgcolor: str,
    indicator_color: str,
) -> tuple[ft.NavigationBar, list[str]]:
    tabs = mobile_tabs_for_keys(nav_keys)
    tab_keys = [t[0] for t in tabs]
    bar = ft.NavigationBar(
        bgcolor=bgcolor,
        indicator_color=indicator_color,
        label_behavior=ft.NavigationBarLabelBehavior.ALWAYS_SHOW,
        selected_index=bottom_nav_index(tabs, get_active_key()),
        destinations=[
            ft.NavigationBarDestination(
                icon=icon,
                selected_icon=selected,
                label=label,
            )
            for _, label, icon, selected in tabs
        ],
        on_change=lambda e: _handle_bottom_nav_change(
            e, tab_keys, on_select, on_more, get_active_key,
        ),
    )
    return bar, tab_keys


def _handle_bottom_nav_change(
    e: ft.ControlEvent,
    tab_keys: list[str],
    on_select: Callable[[str], None],
    on_more: Callable[[], None],
    get_active_key: Callable[[], str],
) -> None:
    idx = int(e.control.selected_index or 0)
    if idx < 0 or idx >= len(tab_keys):
        return
    key = tab_keys[idx]
    if key == "__more__":
        on_more()
        e.control.selected_index = bottom_nav_index_from_keys(
            tab_keys, get_active_key(),
        )
        try:
            e.page.update()
        except Exception:
            pass
        return
    on_select(key)


def build_quick_action_bar(
    *,
    can_sales: bool,
    can_expenses: bool,
    can_inventory: bool,
    on_record_sale: Callable[[], None],
    on_add_expense: Callable[[], None],
    on_add_product: Callable[[], None],
    primary_color: str,
    text_color: str,
    surface_color: str,
    border_color: str,
) -> ft.Container | None:
    actions: list[ft.Control] = []
    if can_sales:
        actions.append(
            ft.Button(
                "Record Sale",
                icon=ft.Icons.POINT_OF_SALE,
                expand=True,
                height=44,
                on_click=lambda _: on_record_sale(),
                style=ft.ButtonStyle(
                    bgcolor=primary_color,
                    color=text_color,
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                    elevation=0,
                ),
            )
        )
    if can_expenses:
        actions.append(
            ft.OutlinedButton(
                "Add Expense",
                icon=ft.Icons.RECEIPT_LONG_OUTLINED,
                expand=True,
                height=44,
                on_click=lambda _: on_add_expense(),
                style=ft.ButtonStyle(
                    color=primary_color,
                    side=ft.BorderSide(1, border_color),
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                ),
            )
        )
    elif can_inventory:
        actions.append(
            ft.OutlinedButton(
                "Add Product",
                icon=ft.Icons.ADD_BOX_OUTLINED,
                expand=True,
                height=44,
                on_click=lambda _: on_add_product(),
                style=ft.ButtonStyle(
                    color=primary_color,
                    side=ft.BorderSide(1, border_color),
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                ),
            )
        )
    if not actions:
        return None
    return ft.Container(
        content=ft.Row(actions, spacing=8),
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        bgcolor=surface_color,
        border=ft.Border(top=ft.BorderSide(1, border_color)),
    )


def build_business_pulse_card(
    *,
    summary: str,
    alerts: list[str],
    primary_color: str,
    on_view_details: Callable[[], None] | None,
    on_take_action: Callable[[], None] | None,
    card_bg: str,
    border_color: str,
    text_color: str,
    muted_color: str,
) -> ft.Container:
    alert_row = ft.Row(
        [
            ft.Container(
                content=ft.Text(a, size=10, color=primary_color, weight=ft.FontWeight.W_600),
                bgcolor=f"{primary_color}18",
                border_radius=20,
                padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            )
            for a in alerts[:3]
        ],
        spacing=6,
        wrap=True,
    )
    buttons: list[ft.Control] = []
    if on_view_details:
        buttons.append(
            ft.TextButton(
                "View Details",
                on_click=lambda _: on_view_details(),
                style=ft.ButtonStyle(color=primary_color),
            )
        )
    if on_take_action:
        buttons.append(
            ft.Button(
                "Take Action",
                on_click=lambda _: on_take_action(),
                height=36,
                style=ft.ButtonStyle(
                    bgcolor=primary_color,
                    color=P("white"),
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                    elevation=0,
                ),
            )
        )
    pulse = card(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(ft.Icons.AUTO_AWESOME_OUTLINED, color=primary_color, size=20),
                        ft.Text(
                            "Business Pulse",
                            size=14,
                            color=text_color,
                            weight=ft.FontWeight.W_600,
                            expand=True,
                        ),
                    ],
                    spacing=8,
                ),
                ft.Text(summary, size=12, color=muted_color),
                alert_row if alerts else ft.Container(height=0),
                ft.Row(buttons, spacing=8) if buttons else ft.Container(height=0),
            ],
            spacing=8,
            tight=True,
        ),
        padding=16,
    )
    # Keep caller-provided surface colors when theme differs from parent shell.
    pulse.bgcolor = card_bg
    pulse.border = ft.Border.all(1, border_color)
    return pulse


def compose_business_pulse(
    *,
    revenue: float,
    net: float,
    margin_pct: float,
    low_stock_count: int,
    sales_count: int,
    expense_count: int,
) -> tuple[str, list[str]]:
    """Rule-based pulse text (no LLM) for mobile dashboard."""
    alerts: list[str] = []
    parts: list[str] = []

    if revenue > 0 and margin_pct >= 10:
        parts.append(f"Sales are healthy with {margin_pct:.0f}% net margin")
    elif revenue > 0:
        parts.append("Revenue is coming in — keep an eye on margins")
    else:
        parts.append("Record your first sale to start tracking performance")

    if low_stock_count:
        alerts.append(f"{low_stock_count} low stock")
        parts.append(f"{low_stock_count} product(s) need restocking")
    else:
        parts.append("inventory levels look stable")

    if net < 0 and expense_count:
        alerts.append("Costs exceed revenue")
    if sales_count:
        alerts.append(f"{sales_count} sales logged")

    summary = ". ".join(parts[:3]).capitalize() + "."
    return summary, alerts
