"""Reusable Flet pagination controls for list views."""

from __future__ import annotations

import flet as ft
from utils.pagination import Page

from ui.theme import P


def pagination_row(
    pg: Page,
    *,
    on_page,
) -> ft.Row:
    info = ft.Text(
        f"Page {pg.page} of {pg.total_pages}  ·  {pg.total:,} total",
        color=P("muted"),
        size=12,
    )

    def go(delta: int):
        def fn(_):
            on_page(pg.page + delta)
        return fn

    return ft.Row(
        [
            ft.IconButton(
                ft.Icons.CHEVRON_LEFT,
                icon_color=P("primary") if pg.has_prev else P("muted"),
                disabled=not pg.has_prev,
                on_click=go(-1),
                tooltip="Previous page",
            ),
            info,
            ft.IconButton(
                ft.Icons.CHEVRON_RIGHT,
                icon_color=P("primary") if pg.has_next else P("muted"),
                disabled=not pg.has_next,
                on_click=go(1),
                tooltip="Next page",
            ),
        ],
        alignment=ft.MainAxisAlignment.CENTER,
        spacing=4,
    )
