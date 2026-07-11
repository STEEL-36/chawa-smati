import os
import base64
import io
from datetime import datetime

import flet as ft  # type: ignore
from ui.theme import P
from ui.brand_mark import brand_logo as brand_logo_widget
from ui.responsive import layout_tier, viewport_width
from utils.app_branding import APP_NAME, APP_TAGLINE, merge_branding

# Landing marketing identity (copy only — UI layout unchanged).
LANDING_PRODUCT = "Chawa Smart ERP"
LANDING_TAGLINE = "Cloud ERP for finance, operations, and growth"


def _landing_pad_x(page: ft.Page | None) -> int:
    w = viewport_width(page) if page else 1200
    if w <= 599:
        return 16
    if w <= 1023:
        return 28
    return 52


def _landing_pad_y(page: ft.Page | None) -> int:
    w = viewport_width(page) if page else 1200
    if w <= 599:
        return 32
    if w <= 1023:
        return 44
    return 56


def _title_size(page: ft.Page | None, desktop: int) -> int:
    tier = layout_tier(page) if page else "desktop"
    if tier == "phone":
        return max(24, int(desktop * 0.52))
    if tier == "tablet":
        return max(30, int(desktop * 0.72))
    return desktop


def build_landing(on_login, on_register=None, allow_register=True,
                  theme_mode="light", on_toggle_theme=None,
                  branding: dict | None = None,
                  page: ft.Page | None = None) -> ft.Column:
    b = merge_branding(branding)
    brand_name = (b.get("brand_name") or APP_NAME).strip()
    brand_tagline = (b.get("tagline") or APP_TAGLINE).strip()
    brand_logo_url = (b.get("logo_url") or "").strip()
    brand_contact = (b.get("contact") or "").strip()
    brand_footer = (b.get("footer_text") or "").strip()
    support_email = (b.get("support_email") or "").strip()
    sales_email = (b.get("sales_email") or support_email).strip()
    office_address = (b.get("invoice_address") or "").strip()
    section_pad_x = _landing_pad_x(page)
    section_pad_y = _landing_pad_y(page)
    compact = page is not None and layout_tier(page) == "phone"
    primary_cta = "Start Free Trial"
    current_year = datetime.now().year
    _dark = theme_mode == "dark"
    lift_shadow = [
        ft.BoxShadow(blur_radius=10, color="#00000055" if _dark else "#0F172A0C", offset=ft.Offset(0, 4)),
    ] if _dark else [
        ft.BoxShadow(blur_radius=2, color="#0F172A08", offset=ft.Offset(0, 1)),
        ft.BoxShadow(blur_radius=16, color="#0F172A0C", offset=ft.Offset(0, 6)),
    ]
    base_shadow = [
        ft.BoxShadow(blur_radius=6, color="#00000044" if _dark else "#0F172A0A", offset=ft.Offset(0, 2)),
    ] if _dark else [
        ft.BoxShadow(blur_radius=2, color="#0F172A06", offset=ft.Offset(0, 1)),
        ft.BoxShadow(blur_radius=10, color="#0F172A0A", offset=ft.Offset(0, 3)),
    ]
    _landing_dir = os.path.normpath(
        os.path.join(os.path.dirname(__file__), "..", "assets", "landing")
    )
    _landing_uri_cache: dict[str, str] = {}

    def _landing_img(filename: str, *, zoom: float = 1.0) -> str:
        """Embed PNG as data URI — Flet web often fails on /assets/ Image src."""
        p = os.path.join(_landing_dir, filename)
        if not os.path.isfile(p):
            return ""
        try:
            mtime = os.path.getmtime(p)
        except OSError:
            return ""
        cache_key = f"{filename}:{mtime}:{zoom}"
        if cache_key in _landing_uri_cache:
            return _landing_uri_cache[cache_key]
        try:
            with open(p, "rb") as fh:
                raw = fh.read()
            if zoom > 1.0:
                try:
                    from PIL import Image

                    img = Image.open(io.BytesIO(raw)).convert("RGB")
                    w, h = img.size
                    zw = max(1, int(w / zoom))
                    zh = max(1, int(h / zoom))
                    left = (w - zw) // 2
                    top = (h - zh) // 2
                    img = img.crop((left, top, left + zw, top + zh))
                    buf = io.BytesIO()
                    img.save(buf, format="PNG", optimize=True)
                    raw = buf.getvalue()
                except Exception:
                    pass
            uri = f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}"
            _landing_uri_cache[cache_key] = uri
            return uri
        except OSError:
            return ""

    _PREVIEW_ZOOM = 1.14
    _FEATURE_PREVIEW_H = 268

    def _landing_preview_image(image_path: str) -> ft.Control:
        """Web-safe preview — FIT_WIDTH inside a clipped frame (no transform/expand)."""
        return ft.Image(
            src=image_path,
            fit=ft.BoxFit.FIT_WIDTH,
            gapless_playback=True,
        )

    # Product screenshots under assets/landing/ (see scripts/generate_landing_previews.py).
    preview_assets = {
        "hero_pos": _landing_img("hero_pos.png", zoom=_PREVIEW_ZOOM),
        "hero_erp": _landing_img("hero_erp.png", zoom=_PREVIEW_ZOOM),
        "hero_ecom": _landing_img("hero_ecom.png", zoom=_PREVIEW_ZOOM),
        "feature_reports": _landing_img("feature_reports.png", zoom=_PREVIEW_ZOOM),
        "feature_inventory": _landing_img("feature_inventory.png", zoom=_PREVIEW_ZOOM),
        "feature_invoices": _landing_img("feature_invoices.png", zoom=_PREVIEW_ZOOM),
        "feature_pos": _landing_img("feature_pos.png", zoom=_PREVIEW_ZOOM),
        "feature_accounting": _landing_img("feature_accounting.png", zoom=_PREVIEW_ZOOM),
        "feature_hr": _landing_img("feature_hr.png", zoom=_PREVIEW_ZOOM),
    }
    landing_ref: dict[str, ft.Column | None] = {"control": None}
    scroll_meta = {"max_extent": 0.0}
    nav_state = {"active": "products_anchor"}
    nav_btns: dict[str, ft.TextButton] = {}

    def _apply_nav_active():
        for key, btn in nav_btns.items():
            active = key == nav_state["active"]
            btn.style = ft.ButtonStyle(
                color=P("primary") if active else P("text"),
                overlay_color=P("surface"),
            )
        try:
            top_links.update()
        except Exception:
            pass

    def _scroll_to(section_key: str):
        async def _jump_async(page: ft.Page, target: ft.Column):
            # Flet 0.84+ exposes async scroll_to; run it via page.run_task.
            try:
                await target.scroll_to(scroll_key=section_key, duration=450)
            except Exception:
                # Compatibility fallback for builds using key=...
                try:
                    await target.scroll_to(key=section_key, duration=450)
                except Exception:
                    pass
            try:
                page.update()
            except Exception:
                pass

        def fn(e):
            nav_state["active"] = section_key
            _apply_nav_active()
            target = landing_ref.get("control")
            if not target:
                return
            page = getattr(e, "page", None)
            if page is not None:
                try:
                    page.run_task(_jump_async, page, target)
                except Exception:
                    pass
            else:
                try:
                    target.update()
                except Exception:
                    pass
        return fn

    def _bind_hover_lift(card: ft.Container) -> ft.Container:
        def _on_hover(e: ft.HoverEvent):
            hovered = e.data == "true"
            card.shadow = lift_shadow if hovered else base_shadow
            try:
                card.update()
            except Exception:
                pass

        card.animate = ft.Animation(150, ft.AnimationCurve.EASE_OUT)
        card.on_hover = _on_hover
        return card

    def panel(title: str, desc: str, icon) -> ft.Container:
        return _bind_hover_lift(ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                ft.Container(
                                content=ft.Icon(icon, color=P("muted"), size=18),
                                bgcolor=P("bg"),
                                border_radius=10,
                                padding=ft.Padding.all(10),
                            ),
                            ft.Text(title, color=P("text"), size=13, weight=ft.FontWeight.W_600),
                        ],
                        spacing=8,
                    ),
                    ft.Text(desc, color=P("muted"), size=12),
                ],
                spacing=8,
            ),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=16,
            padding=ft.Padding.all(18),
            expand=True,
            shadow=base_shadow,
        ))

    async def _launch_url(url: str):
        if page is not None:
            await page.launch_url(url)

    def _contact_card(icon, label: str, value: str, *, url: str = "") -> ft.Container:
        if url and page is not None:
            value_ctrl: ft.Control = ft.TextButton(
                value,
                on_click=lambda _: page.run_task(_launch_url, url),
                style=ft.ButtonStyle(
                    color=P("text"),
                    overlay_color=P("accent"),
                    padding=ft.Padding.all(0),
                ),
            )
        else:
            value_ctrl = ft.Text(
                value,
                color=P("text"),
                size=13,
                weight=ft.FontWeight.W_500,
            )
        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        width=40,
                        height=40,
                        border_radius=10,
                        bgcolor=P("accent"),
                        alignment=ft.Alignment.CENTER,
                        content=ft.Icon(icon, color=P("primary"), size=20),
                    ),
                    ft.Column(
                        [
                            ft.Text(label, color=P("muted"), size=11, weight=ft.FontWeight.W_600),
                            value_ctrl,
                        ],
                        spacing=4,
                        tight=True,
                    ),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=14,
            padding=ft.Padding.all(16),
            shadow=base_shadow,
        )

    contact_anchor = ft.Container(key=ft.ScrollKey("contact_anchor"), height=1)

    def _nav_btn(label: str, key: str) -> ft.TextButton:
        btn = ft.TextButton(
            label,
            on_click=_scroll_to(key),
            style=ft.ButtonStyle(color=P("text"), overlay_color=P("surface")),
        )
        nav_btns[key] = btn
        return btn

    top_links = ft.Row(
        [
            _nav_btn("Products", "products_anchor"),
            _nav_btn("Pricing", "pricing_anchor"),
            _nav_btn("Features", "features_anchor"),
            _nav_btn("Partners", "partners_anchor"),
            _nav_btn("Customer", "customer_anchor"),
            _nav_btn("Contact", "contact_anchor"),
        ],
        spacing=0,
        visible=not compact,
        )

    async def _open_menu():
        if page is not None:
            await page.show_drawer()

    async def _drawer_pick(section_key: str):
        if page is not None:
            await page.close_drawer()
        nav_state["active"] = section_key
        _apply_nav_active()
        target = landing_ref.get("control")
        if target and page is not None:
            try:
                await target.scroll_to(scroll_key=section_key, duration=450)
            except Exception:
                try:
                    await target.scroll_to(key=section_key, duration=450)
                except Exception:
                    pass
            try:
                page.update()
            except Exception:
                pass

    menu_drawer = ft.NavigationDrawer(
        bgcolor=P("surface"),
        controls=[
            ft.Container(
                padding=ft.Padding.all(16),
                content=brand_logo_widget(src=brand_logo_url, width=120, height=34, system=True),
            ),
            ft.Divider(height=1, color=P("border")),
            *[
                ft.ListTile(
                    title=label,
                    leading=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=P("muted"), size=18),
                    on_click=lambda e, k=key: page.run_task(_drawer_pick, k) if page else None,
                )
                for label, key in [
                    ("Products", "products_anchor"),
                    ("Pricing", "pricing_anchor"),
                    ("Features", "features_anchor"),
                    ("Partners", "partners_anchor"),
                    ("Customer Stories", "customer_anchor"),
                    ("Contact", "contact_anchor"),
                ]
            ],
            ft.Divider(height=1, color=P("border")),
            ft.Container(
                padding=ft.Padding.all(12),
                content=ft.Column([
                    ft.OutlinedButton(
                        "Sign In",
                        on_click=lambda _: on_login(),
                        style=ft.ButtonStyle(
                            side=ft.BorderSide(1, P("border")),
                            color=P("text"),
                            shape=ft.RoundedRectangleBorder(radius=12),
                        ),
                    ),
                    ft.Button(
                        primary_cta,
                        visible=allow_register,
                        on_click=lambda _: on_register() if on_register else None,
                        style=ft.ButtonStyle(
                            bgcolor=P("primary"),
                            color=P("white"),
                            shape=ft.RoundedRectangleBorder(radius=12),
                            elevation=0,
                        ),
                    ),
                ], spacing=8),
            ),
        ],
    )
    if page is not None and compact:
        page.drawer = menu_drawer

    nav_actions = ft.Row([
        ft.Row([
            ft.Text(
                "Dark" if theme_mode == "dark" else "Light",
                color=P("muted"),
                size=11,
                visible=not compact,
            ),
            ft.Switch(
                value=theme_mode == "dark",
                on_change=lambda e: on_toggle_theme() if on_toggle_theme else None,
                active_color=P("primary"),
            ),
        ], spacing=6, visible=not compact and on_toggle_theme is not None),
        ft.OutlinedButton(
            "Sign In", on_click=lambda _: on_login(),
            style=ft.ButtonStyle(
                side=ft.BorderSide(1, P("border")), color=P("text"),
                overlay_color=P("surface"),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            visible=not compact,
        ),
        ft.Button(
            primary_cta, on_click=lambda _: on_register() if on_register else None,
            style=ft.ButtonStyle(
                bgcolor=P("primary"), color=P("white"),
                overlay_color=P("primary"),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            visible=allow_register and not compact,
        ),
        ft.IconButton(
            ft.Icons.MENU,
            icon_color=P("text"),
            tooltip="Menu",
            on_click=lambda e: page.run_task(_open_menu) if page else None,
            visible=compact,
        ),
    ], spacing=8)

    # Nav — KiliMax-style: logo left, links center-right, single CTA
    nav = ft.Container(
        content=ft.Row([
            brand_logo_widget(src=brand_logo_url, width=132, height=36, system=True),
            ft.Container(expand=True),
            top_links,
            nav_actions,
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=P("surface"),
        border=ft.Border(bottom=ft.BorderSide(1, P("border"))),
        padding=ft.Padding.symmetric(horizontal=section_pad_x, vertical=14),
    )

    def metric_card(value: str, label: str, delta: str) -> ft.Container:
        return _bind_hover_lift(
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text(value, color=P("text"), size=26, weight=ft.FontWeight.W_600),
                        ft.Text(label, color=P("muted"), size=11),
                        ft.Text(delta, color=P("primary"), size=11, weight=ft.FontWeight.W_600),
                    ],
                    spacing=4,
                ),
                bgcolor=P("surface"),
                border=ft.Border.all(1, P("border")),
                border_radius=16,
                padding=ft.Padding.all(18),
                shadow=base_shadow,
            )
        )

    def feature_card(title: str, subtitle: str, desc: str, icon, image_path: str = "") -> ft.Container:
        if image_path:
            preview = _landing_preview_image(image_path)
        else:
            preview = ft.Column([
                ft.Row([
                    ft.Container(width=36, height=6, border_radius=3, bgcolor=P("primary")),
                    ft.Container(expand=True),
                    ft.Icon(icon, color=P("primary"), size=14),
                ]),
                ft.Container(expand=True),
                ft.Row([
                    ft.Container(width=56, height=28, border_radius=8, bgcolor=P("surface")),
                    ft.Container(width=56, height=28, border_radius=8, bgcolor=P("surface")),
                    ft.Container(width=56, height=28, border_radius=8, bgcolor=P("surface")),
                ], spacing=6),
            ], spacing=8)
        return _bind_hover_lift(
            ft.Container(
                content=ft.Column(
                    [
                        ft.Container(
                            height=_FEATURE_PREVIEW_H,
                            border_radius=12,
                            bgcolor="#EEF2F6",
                            padding=ft.Padding.all(2),
                            clip_behavior=ft.ClipBehavior.HARD_EDGE,
                            alignment=ft.Alignment.CENTER,
                            content=preview,
                        ),
                        ft.Text(subtitle, color=P("brand_orange"), size=11, weight=ft.FontWeight.W_600),
                        ft.Text(title, color=P("text"), size=18, weight=ft.FontWeight.W_600),
                        ft.Text(desc, color=P("muted"), size=12),
                    ],
                    spacing=10,
                ),
                bgcolor=P("surface"),
                border=ft.Border.all(1, P("border")),
                border_radius=16,
                padding=ft.Padding.all(16),
                shadow=base_shadow,
            )
        )

    tab_state = {"key": "pos"}
    tab_config = {
        "pos": {
            "title": "Point of Sale Built for High-Volume Retail",
            "desc": "Eliminate checkout bottlenecks with multi-terminal POS, offline resilience, and instant sync to inventory and accounting—so every sale updates stock, revenue, and cash position in real time.",
            "label": "Point of Sale",
            "image": preview_assets["hero_pos"],
            "m1": ("TZS 428M", "Daily Sales", "+18.4%"),
            "m2": ("1,284", "Transactions", "Same-day"),
            "m3": ("98.2%", "Stock Accuracy", "All branches"),
        },
        "erp": {
            "title": f"{LANDING_PRODUCT}: One System for Every Department",
            "desc": "Replace disconnected spreadsheets with a single cloud ERP for purchasing, warehousing, accounting, HR, and approvals—standardized workflows, audit-ready records, and leadership visibility from day one.",
            "label": "Executive Dashboard",
            "image": preview_assets["hero_erp"],
            "m1": ("37.0%", "Net Margin", "+3.1 pts"),
            "m2": ("12", "Active Branches", "Unified"),
            "m3": ("20 hrs", "Reporting Time Saved", "Per week"),
        },
        "ecom": {
            "title": "Business Intelligence for Faster Decisions",
            "desc": "Move from static reports to live executive dashboards—track revenue, cash flow, inventory performance, and team productivity with KPIs that surface what needs attention before it becomes a problem.",
            "label": "Analytics & KPIs",
            "image": preview_assets["hero_ecom"],
            "m1": ("24/7", "Live Dashboards", "Always current"),
            "m2": ("3x", "Faster Close", "Month-end"),
            "m3": ("99.1%", "Data Integrity", "Audit ready"),
        },
    }

    def _suite_preview_panel(image_path: str) -> ft.Control:
        if image_path:
            return _landing_preview_image(image_path)
        return ft.Container(
            expand=True,
            bgcolor=P("accent"),
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(ft.Icons.DASHBOARD_OUTLINED, color=P("primary"), size=44),
        )

    suite_title = ft.Text(tab_config["pos"]["title"], color=P("text"), size=_title_size(page, 32), weight=ft.FontWeight.W_600)
    suite_desc = ft.Text(tab_config["pos"]["desc"], color=P("muted"), size=14)
    suite_label = ft.Text(tab_config["pos"]["label"], color=P("text"), size=13, weight=ft.FontWeight.W_600)
    suite_preview_holder = ft.Container(
        height=168,
        border_radius=12,
        bgcolor="#EEF2F6",
        padding=ft.Padding.all(2),
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        content=_suite_preview_panel(tab_config["pos"]["image"]),
    )
    suite_metrics_row = ft.ResponsiveRow([
        ft.Container(col={"sm": 6, "md": 4}, content=metric_card(*tab_config["pos"]["m1"])),
        ft.Container(col={"sm": 6, "md": 4}, content=metric_card(*tab_config["pos"]["m2"])),
        ft.Container(col={"sm": 6, "md": 4}, content=metric_card(*tab_config["pos"]["m3"])),
    ], spacing=8, run_spacing=8)
    tab_chips: dict[str, ft.Container] = {}

    def _refresh_tabs(page: ft.Page):
        cfg = tab_config[tab_state["key"]]
        suite_title.value = cfg["title"]
        suite_desc.value = cfg["desc"]
        suite_label.value = cfg["label"]
        suite_preview_holder.content = _suite_preview_panel(cfg["image"])
        suite_metrics_row.controls = [
            ft.Container(col={"sm": 6, "md": 4}, content=metric_card(*cfg["m1"])),
            ft.Container(col={"sm": 6, "md": 4}, content=metric_card(*cfg["m2"])),
            ft.Container(col={"sm": 6, "md": 4}, content=metric_card(*cfg["m3"])),
        ]
        for key, chip in tab_chips.items():
            on = key == tab_state["key"]
            chip.bgcolor = P("primary") if on else P("surface")
            chip.border = ft.Border.all(1, P("primary") if on else P("accent"))
            txt = chip.content
            if isinstance(txt, ft.Text):
                txt.color = P("white") if on else P("text")
                txt.weight = ft.FontWeight.BOLD if on else ft.FontWeight.NORMAL
        page.update()

    def _tab_chip(key: str, label: str) -> ft.Container:
        active = key == tab_state["key"]
        chip = ft.Container(
            content=ft.Text(label, color=P("white") if active else P("text"), size=12, weight=ft.FontWeight.BOLD if active else ft.FontWeight.NORMAL),
            bgcolor=P("primary") if active else P("surface"),
            border=ft.Border.all(1, P("primary") if active else P("accent")),
            border_radius=24,
            padding=ft.Padding.symmetric(horizontal=18, vertical=10),
            on_click=lambda e: (tab_state.__setitem__("key", key), _refresh_tabs(e.page)),
        )
        tab_chips[key] = chip
        return chip

    def _device_mockup() -> ft.Control:
        """KiliMax-style tablet + phone product preview (pure UI when no hero PNG)."""
        tablet_w = 320 if compact else 480
        phone_w = 120 if compact else 150
        return ft.Container(
            content=ft.Stack(
                [
                    ft.Container(
                        width=tablet_w,
                        height=200 if compact else 260,
                        bgcolor=P("surface"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=16,
                        shadow=lift_shadow,
                        padding=ft.Padding.all(10),
                        content=ft.Column(
                            [
                                ft.Row([
                                    ft.Container(width=40, height=6, border_radius=3, bgcolor=P("primary")),
                                    ft.Text("Executive Dashboard", size=9, color=P("muted"), weight=ft.FontWeight.W_600),
                                ], spacing=6),
                                ft.Container(
                                    bgcolor=f"{P('primary')}18",
                                    border_radius=8,
                                    padding=ft.Padding.all(8),
                                    content=ft.Column([
                                        ft.Text("Revenue & Margin", size=9, color=P("primary"), weight=ft.FontWeight.BOLD),
                                        ft.Text("MTD: TZS 237M · Margin 37.0%", size=8, color=P("muted")),
                                    ], spacing=2, tight=True),
                                ),
                                ft.Row([
                                    ft.Container(expand=True, height=48, bgcolor=P("accent"), border_radius=6),
                                    ft.Container(expand=True, height=48, bgcolor=P("accent"), border_radius=6),
                                ], spacing=6),
                            ],
                            spacing=8,
                            tight=True,
                        ),
                    ),
                    ft.Container(
                        right=0,
                        bottom=-8,
                        width=phone_w,
                        height=170 if compact else 210,
                        bgcolor=P("surface"),
                        border=ft.Border.all(2, P("border")),
                        border_radius=18,
                        shadow=lift_shadow,
                        padding=ft.Padding.all(8),
                        content=ft.Column([
                            ft.Row([
                                ft.CircleAvatar(content=ft.Text("J", size=8, color=P("white")), radius=10, bgcolor=P("primary")),
                                ft.Text("Mobile KPIs", size=7, color=P("text"), weight=ft.FontWeight.W_600),
                            ], spacing=4),
                            ft.Container(expand=True, bgcolor=P("accent"), border_radius=6),
                            ft.Row([
                                ft.Container(expand=True, height=14, bgcolor=P("primary"), border_radius=4),
                                ft.Container(expand=True, height=14, bgcolor=P("accent"), border_radius=4),
                            ], spacing=4),
                        ], spacing=6),
                    ),
                ],
                width=tablet_w + 20,
                height=220 if compact else 280,
            ),
            alignment=ft.Alignment.CENTER,
            padding=ft.Padding.only(top=12),
        )

    hero_headline = ft.Text(
        text_align=ft.TextAlign.CENTER,
        spans=[
            ft.TextSpan("One Intelligent ", ft.TextStyle(color=P("text"), size=_title_size(page, 44), weight=ft.FontWeight.BOLD)),
            ft.TextSpan("Cloud ERP", ft.TextStyle(color=P("primary"), size=_title_size(page, 44), weight=ft.FontWeight.BOLD)),
            ft.TextSpan(" for Your Entire ", ft.TextStyle(color=P("text"), size=_title_size(page, 44), weight=ft.FontWeight.BOLD)),
            ft.TextSpan("Organization", ft.TextStyle(color=P("primary"), size=_title_size(page, 44), weight=ft.FontWeight.BOLD)),
        ],
    )

    # Hero — KiliMax-style centered narrative + device mockup
    hero = ft.Container(
        key="hero",
        content=ft.Column(
            [
                hero_headline,
                ft.Text(
                    f"{LANDING_PRODUCT} unifies sales, inventory, finance, HR, procurement, and reporting "
                    "in a single secure cloud platform—giving leaders real-time visibility and teams "
                    "one source of truth across every branch.",
                    color=P("muted"),
                    size=15 if not compact else 13,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    "Enterprise-grade cloud ERP · Role-based security · Built for multi-branch operations",
                    color=P("muted"),
                    size=12 if not compact else 11,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Container(height=4),
                ft.Button(
                    primary_cta if allow_register else "Sign In",
                    on_click=lambda _: on_register() if (on_register and allow_register) else on_login(),
                    style=ft.ButtonStyle(
                        bgcolor=P("primary"),
                        color=P("white"),
                        padding=ft.Padding.symmetric(horizontal=32, vertical=14),
                        shape=ft.RoundedRectangleBorder(radius=10),
                    ),
                    height=48,
                ),
                ft.Row(
                    [
                        ft.TextButton("Sign In", on_click=lambda _: on_login(), style=ft.ButtonStyle(color=P("muted"))),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    visible=allow_register and compact,
                ),
                _device_mockup(),
                ft.ResponsiveRow(
                    [
                        ft.Container(col={"sm": 12, "md": 4}, content=metric_card("TZS 237M", "Revenue Tracked", "+22% YoY")),
                        ft.Container(col={"sm": 12, "md": 4}, content=metric_card("98.2%", "Inventory Accuracy", "All sites")),
                        ft.Container(col={"sm": 12, "md": 4}, content=metric_card("< 4 hrs", "Month-End Close", "Finance")),
                    ],
                    spacing=10,
                    run_spacing=10,
                    visible=not compact,
                ),
            ],
            spacing=16,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=P("bg"),
        padding=ft.Padding.symmetric(vertical=section_pad_y, horizontal=section_pad_x),
    )

    products_anchor = ft.Container(key=ft.ScrollKey("products_anchor"), height=1)
    product_suite = ft.Container(
        content=ft.Column([
            ft.Text(
                "Every Department. One Connected Platform.",
                color=P("text"),
                size=_title_size(page, 48),
                weight=ft.FontWeight.W_600,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                "Chawa Smart ERP links sales floors, warehouses, finance, HR, and leadership "
                "in one centralized ecosystem—eliminating silos, manual handoffs, and delayed decisions.",
                color=P("muted"),
                size=13,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Row(
                [
                    _tab_chip("pos", "Point of Sale"),
                    _tab_chip("erp", "Operations"),
                    _tab_chip("ecom", "Analytics"),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=8,
                wrap=True,
                run_spacing=8,
            ),
            ft.ResponsiveRow([
                ft.Container(
                    col={"sm": 12, "md": 6},
                    content=ft.Column([
                        suite_title,
                        suite_desc,
                        ft.Button(
                            primary_cta if allow_register else "Admin Managed",
                            on_click=lambda _: on_register() if on_register else None,
                            style=ft.ButtonStyle(bgcolor=P("primary"), color=P("white"), shape=ft.RoundedRectangleBorder(radius=10)),
                            disabled=not allow_register,
                        ),
                    ], spacing=12),
                ),
                ft.Container(
                    col={"sm": 12, "md": 6},
                    content=ft.Container(
                        height=280 if compact else 300,
                        border_radius=16,
                        bgcolor=P("surface"),
                        border=ft.Border.all(1, P("border")),
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                        content=ft.Column(
                            [
                                ft.Container(
                                    visible=not compact,
                                    width=120,
                                    bgcolor=P("accent"),
                                    padding=ft.Padding.all(12),
                                    content=ft.Column([
                                        ft.Text("Dashboard", color=P("text"), size=11),
                                        ft.Text("Sales & POS", color=P("muted"), size=11),
                                        ft.Text("Inventory", color=P("muted"), size=11),
                                        ft.Text("Finance", color=P("muted"), size=11),
                                    ], spacing=10),
                                ),
                                ft.Container(
                                    expand=True,
                                    padding=ft.Padding.all(14),
                                    content=ft.Column([
                                        suite_label,
                                        suite_preview_holder,
                                        suite_metrics_row,
                                    ], spacing=10),
                                ),
                            ],
                            spacing=0,
                            expand=True,
                        ) if compact else ft.Row([
                            ft.Container(
                                width=120,
                                bgcolor=P("accent"),
                                border_radius=ft.BorderRadius.only(top_left=16, bottom_left=16),
                                padding=ft.Padding.all(12),
                                content=ft.Column([
                                    ft.Text("Dashboard", color=P("text"), size=11),
                                    ft.Text("Sales & POS", color=P("muted"), size=11),
                                    ft.Text("Inventory", color=P("muted"), size=11),
                                    ft.Text("Finance", color=P("muted"), size=11),
                                ], spacing=10),
                            ),
                            ft.Container(
                                expand=True,
                                padding=ft.Padding.all(14),
                                content=ft.Column([
                                    suite_label,
                                    suite_preview_holder,
                                    suite_metrics_row,
                                ], spacing=10),
                            ),
                        ], spacing=0),
                    ),
                ),
            ], spacing=12, run_spacing=12),
        ], spacing=20,
           horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=P("bg"),
        padding=ft.Padding.symmetric(vertical=section_pad_y, horizontal=section_pad_x),
    )

    partners_anchor = ft.Container(key=ft.ScrollKey("partners_anchor"), height=1)
    integrations_block = ft.Container(
        content=ft.Column(
            [
                ft.Text(
                    "Connect Every Workflow in One Ecosystem",
                    color=P("text"),
                    size=_title_size(page, 32),
                    weight=ft.FontWeight.W_600,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    f"{LANDING_PRODUCT} centralizes information across departments—automating approvals, "
                    "reducing manual reconciliation, and giving teams a shared operational picture in real time.",
                    color=P("muted"),
                    size=14,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.ResponsiveRow(
                    [
                        ft.Container(col={"sm": 12, "md": 4}, content=panel("Real-Time Collaboration", "Sales, warehouse, and finance teams work from the same live data—no duplicate entry or conflicting numbers.", ft.Icons.HUB_OUTLINED)),
                        ft.Container(col={"sm": 12, "md": 4}, content=panel("Operational Automation", "Standardize purchase orders, stock movements, invoicing, and approvals with workflow controls that scale.", ft.Icons.AUTORENEW)),
                        ft.Container(col={"sm": 12, "md": 4}, content=panel("Executive Decision Support", "Leadership dashboards surface revenue, cash flow, and inventory KPIs before variances reach the month-end close.", ft.Icons.INSIGHTS_OUTLINED)),
                    ],
                    spacing=12,
                    run_spacing=12,
                ),
            ],
            spacing=18,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=P("accent"),
        padding=ft.Padding.symmetric(vertical=section_pad_y, horizontal=section_pad_x),
    )

    features_anchor = ft.Container(key=ft.ScrollKey("features_anchor"), height=1)

    features = ft.Container(
        content=ft.Column([
            ft.Container(
                content=            ft.Text("Enterprise Modules", color=P("brand_orange"), size=12, weight=ft.FontWeight.W_600),
                bgcolor=P("accent"),
                border_radius=20,
                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            ),
            ft.Text("Built for How Enterprises Actually Operate", color=P("text"), size=_title_size(page, 40), weight=ft.FontWeight.W_600, text_align=ft.TextAlign.CENTER),
            ft.Text(
                "Each module solves a specific operational challenge—stock visibility, financial control, "
                "workforce management, and customer relationships—within one cloud ERP platform.",
                color=P("muted"),
                size=13,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.ResponsiveRow([
                ft.Container(col={"sm": 12, "md": 4}, content=feature_card("Turn Operational Data into Executive Insight", "Business Intelligence", "Finance leaders move beyond static spreadsheets to live dashboards on revenue, profitability, cash flow, and branch performance—supporting faster, evidence-based decisions.", ft.Icons.QUERY_STATS_OUTLINED, preview_assets["feature_reports"])),
                ft.Container(col={"sm": 12, "md": 4}, content=feature_card("Complete Stock Visibility Across Every Location", "Inventory & Warehousing", "Monitor stock levels, transfers, and replenishment across warehouses and branches with real-time accuracy—reducing stock-outs, overstock, and write-offs.", ft.Icons.INVENTORY_2_OUTLINED, preview_assets["feature_inventory"])),
                ft.Container(col={"sm": 12, "md": 4}, content=feature_card("Professional Invoicing with Faster Collections", "Financial Documents", "Issue branded invoices with your business details, track payment status, and maintain an audit-ready document trail connected to accounts receivable.", ft.Icons.RECEIPT_LONG_OUTLINED, preview_assets["feature_invoices"])),
                ft.Container(col={"sm": 12, "md": 4}, content=feature_card("High-Throughput Checkout Without Backend Friction", "Point of Sale", "Process sales at speed with POS that syncs instantly to inventory and accounting—supporting cash, card, and mobile money across terminals and branches.", ft.Icons.POINT_OF_SALE, preview_assets["feature_pos"])),
                ft.Container(col={"sm": 12, "md": 4}, content=feature_card("Financial Control from General Ledger to Close", "Accounting & Finance", "Manage chart of accounts, journal entries, expenses, and payables in one ledger—shortening close cycles and improving compliance readiness.", ft.Icons.ACCOUNT_BALANCE_OUTLINED, preview_assets["feature_accounting"])),
                ft.Container(col={"sm": 12, "md": 4}, content=feature_card("Workforce Operations with Governance Built In", "HR & Administration", "Coordinate employees, leave, payroll inputs, and role-based access with permissions and audit logs designed for regulated, multi-site organizations.", ft.Icons.GROUPS_OUTLINED, preview_assets["feature_hr"])),
            ], spacing=12, run_spacing=12),
        ], spacing=18, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=P("surface"),
        padding=ft.Padding.symmetric(vertical=section_pad_y, horizontal=section_pad_x),
    )

    pricing_anchor = ft.Container(key=ft.ScrollKey("pricing_anchor"), height=1)

    pricing = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Text("Pricing", color=P("brand_orange"), size=12, weight=ft.FontWeight.W_600),
                    bgcolor=P("accent"),
                    border_radius=20,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                ),
                ft.Text(
                    "Plans That Scale With Your Organization",
                    color=P("text"),
                    size=_title_size(page, 40),
                    weight=ft.FontWeight.W_600,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    "Start with core ERP modules and expand into finance, HR, analytics, and multi-branch "
                    "governance as your operations grow. Every plan includes a free trial.",
                    color=P("muted"),
                    size=13,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.ResponsiveRow(
                    [
                        ft.Container(
                            col={"sm": 12, "md": 4},
                            content=_bind_hover_lift(
                                ft.Container(
                                    content=ft.Column(
                                        [
                                            ft.Text("Starter", color=P("text"), size=18, weight=ft.FontWeight.W_600),
                                            ft.Text("TZS 49 / month", color=P("primary"), size=24, weight=ft.FontWeight.W_600),
                                            ft.Text("Single location, up to 5 users", color=P("muted"), size=12),
                                            ft.Text("Sales · Inventory · Invoicing · POS", color=P("muted"), size=12),
                                            ft.Button(
                                                primary_cta if allow_register else "Admin Managed",
                                                on_click=lambda _: on_register() if on_register else None,
                                                style=ft.ButtonStyle(
                                                    bgcolor=P("primary"),
                                                    color=P("white"),
                                                    shape=ft.RoundedRectangleBorder(radius=12),
                                                    elevation=0,
                                                ),
                                                disabled=not allow_register,
                                            ),
                                        ],
                                        spacing=8,
                                    ),
                                    bgcolor=P("surface"),
                                    border=ft.Border.all(1, P("border")),
                                    border_radius=16,
                                    padding=ft.Padding.all(18),
                                    shadow=base_shadow,
                                )
                            ),
                        ),
                        ft.Container(
                            col={"sm": 12, "md": 4},
                            content=_bind_hover_lift(
                                ft.Container(
                                    content=ft.Column(
                                        [
                                            ft.Row(
                                                [
                                                    ft.Text("Professional", color=P("text"), size=18, weight=ft.FontWeight.W_600),
                                                    ft.Container(
                                                        content=ft.Text("Most Popular", color=P("white"), size=10, weight=ft.FontWeight.W_600),
                                                        bgcolor=P("primary"),
                                                        border_radius=12,
                                                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                                    ),
                                                ],
                                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                            ),
                                            ft.Text("TZS 129 / month", color=P("primary"), size=24, weight=ft.FontWeight.W_600),
                                            ft.Text("Multi-team operations, up to 10 users", color=P("muted"), size=12),
                                            ft.Text("Accounts · Expenses · CRM · Approvals", color=P("muted"), size=12),
                                            ft.Button(
                                                primary_cta if allow_register else "Admin Managed",
                                                on_click=lambda _: on_register() if on_register else None,
                                                style=ft.ButtonStyle(
                                                    bgcolor=P("primary"),
                                                    color=P("white"),
                                                    shape=ft.RoundedRectangleBorder(radius=12),
                                                    elevation=0,
                                                ),
                                                disabled=not allow_register,
                                            ),
                                        ],
                                        spacing=8,
                                    ),
                                    bgcolor=P("surface"),
                                    border=ft.Border.all(1, P("primary")),
                                    border_radius=16,
                                    padding=ft.Padding.all(18),
                                    shadow=lift_shadow,
                                )
                            ),
                        ),
                        ft.Container(
                            col={"sm": 12, "md": 4},
                            content=_bind_hover_lift(
                                ft.Container(
                                    content=ft.Column(
                                        [
                                            ft.Text("Enterprise", color=P("text"), size=18, weight=ft.FontWeight.W_600),
                                            ft.Text("Custom", color=P("primary"), size=24, weight=ft.FontWeight.W_600),
                                            ft.Text("Multi-company & multi-branch governance", color=P("muted"), size=12),
                                            ft.Text("Advanced security · BI · dedicated support", color=P("muted"), size=12),
                                            ft.OutlinedButton(
                                                "Contact Sales",
                                                icon=ft.Icons.SUPPORT_AGENT_OUTLINED,
                                                on_click=_scroll_to("contact_anchor"),
                                                style=ft.ButtonStyle(
                                                    side=ft.BorderSide(1, P("border")),
                                                    color=P("text"),
                                                    shape=ft.RoundedRectangleBorder(radius=12),
                                                ),
                                            ),
                                        ],
                                        spacing=8,
                                    ),
                                    bgcolor=P("surface"),
                                    border=ft.Border.all(1, P("border")),
                                    border_radius=16,
                                    padding=ft.Padding.all(18),
                                    shadow=base_shadow,
                                )
                            ),
                        ),
                    ],
                    spacing=12,
                    run_spacing=12,
                ),
            ],
            spacing=18,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=P("bg"),
        padding=ft.Padding.symmetric(vertical=section_pad_y, horizontal=section_pad_x),
    )

    customer_anchor = ft.Container(key=ft.ScrollKey("customer_anchor"), height=1)

    def _story_card(company: str, title: str, desc: str) -> ft.Container:
        return _bind_hover_lift(
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text(company, color=P("brand_orange"), size=11, weight=ft.FontWeight.W_600),
                        ft.Text(title, color=P("text"), size=16, weight=ft.FontWeight.W_600),
                        ft.Text(desc, color=P("muted"), size=12),
                        ft.TextButton(
                            "Read story",
                            on_click=_scroll_to("customer_anchor"),
                            style=ft.ButtonStyle(color=P("primary")),
                        ),
                    ],
                    spacing=8,
                ),
                bgcolor=P("surface"),
                border=ft.Border.all(1, P("border")),
                border_radius=16,
                padding=ft.Padding.all(18),
                shadow=base_shadow,
            )
        )

    testimonials = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Text("Customer Stories", color=P("brand_orange"), size=12, weight=ft.FontWeight.W_600),
                    bgcolor=P("accent"),
                    border_radius=20,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                ),
                ft.Text(
                    "Proven Results Across Industries",
                    color=P("text"),
                    size=_title_size(page, 34),
                    weight=ft.FontWeight.W_600,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    f"Operations leaders deploy {LANDING_PRODUCT} to reduce manual work, improve financial "
                    "visibility, and standardize processes across branches—with measurable outcomes.",
                    color=P("muted"),
                    size=14,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.ResponsiveRow(
                    [
                        ft.Container(col={"sm": 12, "md": 4}, content=_story_card("Kilimanjaro Retail Group", "Inventory accuracy rose from 81% to 98% in 90 days", "After consolidating 38 stores onto Chawa Smart ERP, stock variances dropped sharply and regional managers gained same-day visibility into sales and replenishment.")),
                        ft.Container(col={"sm": 12, "md": 4}, content=_story_card("Nyanza Manufacturing", "Month-end close shortened from 9 days to 3", "Finance replaced parallel spreadsheets with one ledger, automated expense approvals, and executive dashboards—freeing the team for analysis instead of reconciliation.")),
                        ft.Container(col={"sm": 12, "md": 4}, content=_story_card("Coastal Logistics Ltd", "Reporting time cut by 70% across 6 branches", "Unified purchasing, warehousing, and invoicing eliminated duplicate data entry. Leadership now reviews branch KPIs in a single analytics workspace each morning.")),
                    ],
                    spacing=12,
                    run_spacing=12,
                ),
            ],
            spacing=18,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=P("bg"),
        padding=ft.Padding.symmetric(vertical=section_pad_y, horizontal=section_pad_x),
    )

    def _faq_row(question: str, answer: str) -> ft.Container:
        return ft.Container(
            content=ft.Column(
                [
                    ft.Text(question, color=P("text"), size=14, weight=ft.FontWeight.W_600),
                    ft.Text(answer, color=P("muted"), size=12),
                ],
                spacing=6,
            ),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=12,
            padding=ft.Padding.all(16),
        )

    faq = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Text("FAQs", color=P("brand_orange"), size=12, weight=ft.FontWeight.W_600),
                    bgcolor=P("accent"),
                    border_radius=20,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                ),
                ft.Text("Frequently Asked Questions", color=P("text"), size=_title_size(page, 34), weight=ft.FontWeight.W_600, text_align=ft.TextAlign.CENTER),
                ft.Text(f"Answers about {LANDING_PRODUCT}", color=P("muted"), size=14, text_align=ft.TextAlign.CENTER),
                ft.ResponsiveRow(
                    [
                        ft.Container(col={"sm": 12, "md": 6}, content=_faq_row("How long does implementation take?", "Most organizations begin with core modules—sales, inventory, and finance—within days. Phased rollouts for HR, procurement, and multi-branch operations typically follow over 2–6 weeks with guided onboarding.")),
                        ft.Container(col={"sm": 12, "md": 6}, content=_faq_row("Can we migrate existing business data?", "Yes. Import products, customers, opening balances, and chart-of-accounts structures during setup. Our team supports structured migration from spreadsheets and legacy SQLite exports.")),
                        ft.Container(col={"sm": 12, "md": 6}, content=_faq_row("How is data secured in the cloud?", "Role-based permissions, audit logs, HTTPS encryption, and production-grade PostgreSQL hosting. Sensitive actions require authorized roles; activity is traceable for compliance reviews.")),
                        ft.Container(col={"sm": 12, "md": 6}, content=_faq_row("Are automatic backups included?", "Production deployments include scheduled database backups and recovery procedures. Your operational data is protected against accidental loss and hardware failure.")),
                        ft.Container(col={"sm": 12, "md": 6}, content=_faq_row("Does Chawa Smart ERP support multiple branches?", "Yes. Manage inventory, sales, and financial reporting across branches and warehouses from one platform—with consolidated dashboards and branch-level drill-down.")),
                        ft.Container(col={"sm": 12, "md": 6}, content=_faq_row("Can we customize workflows and permissions?", "Administrators configure role-based access, approval routing, expense limits, and module visibility per team—without changing the core ERP architecture.")),
                        ft.Container(col={"sm": 12, "md": 6}, content=_faq_row("Is mobile access available?", "The interface adapts to phone, tablet, and desktop browsers. Field teams and managers can review KPIs, approve requests, and monitor operations from any device on your network.")),
                        ft.Container(col={"sm": 12, "md": 6}, content=_faq_row("What support is available?", "Email and in-app guidance for all plans. Enterprise customers receive priority onboarding, dedicated support channels, and implementation assistance for complex deployments.")),
                    ],
                    spacing=10,
                    run_spacing=10,
                ),
            ],
            spacing=18,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=P("bg"),
        padding=ft.Padding.symmetric(vertical=section_pad_y, horizontal=section_pad_x),
    )

    contact_section = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Text("Contact", color=P("brand_orange"), size=12, weight=ft.FontWeight.W_600),
                    bgcolor=P("accent"),
                    border_radius=20,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                ),
                ft.Text(
                    "Talk to our team",
                    color=P("text"),
                    size=_title_size(page, 34),
                    weight=ft.FontWeight.W_600,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    f"Questions about {LANDING_PRODUCT}, pricing, or enterprise rollout? "
                    "Reach sales or support — we respond within one business day.",
                    color=P("muted"),
                    size=14,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.ResponsiveRow(
                    [
                        ft.Container(
                            col={"sm": 12, "md": 6},
                            content=_contact_card(
                                ft.Icons.MAIL_OUTLINED,
                                "Sales",
                                sales_email,
                                url=f"mailto:{sales_email}",
                            ),
                        ),
                        ft.Container(
                            col={"sm": 12, "md": 6},
                            content=_contact_card(
                                ft.Icons.SUPPORT_AGENT_OUTLINED,
                                "Support",
                                support_email,
                                url=f"mailto:{support_email}",
                            ),
                        ),
                        ft.Container(
                            col={"sm": 12, "md": 6},
                            content=_contact_card(
                                ft.Icons.PHONE_OUTLINED,
                                "Phone",
                                brand_contact,
                                url=f"tel:{brand_contact.replace(' ', '')}" if brand_contact else "",
                            ),
                        ),
                        ft.Container(
                            col={"sm": 12, "md": 6},
                            content=_contact_card(
                                ft.Icons.LOCATION_ON_OUTLINED,
                                "Office",
                                office_address,
                            ),
                        ),
                    ],
                    spacing=12,
                    run_spacing=12,
                ),
                *(
                    [ft.Text(brand_footer, color=P("muted"), size=12, text_align=ft.TextAlign.CENTER)]
                    if brand_footer
                    else []
                ),
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Email sales",
                            icon=ft.Icons.MAIL_OUTLINED,
                            on_click=lambda _: page.run_task(_launch_url, f"mailto:{sales_email}")
                            if page
                            else None,
                            style=ft.ButtonStyle(
                                side=ft.BorderSide(1, P("border")),
                                color=P("text"),
                                shape=ft.RoundedRectangleBorder(radius=12),
                            ),
                        ),
                        ft.Button(
                            primary_cta if allow_register else "Sign In",
                            icon=ft.Icons.ROCKET_LAUNCH_OUTLINED if allow_register else ft.Icons.LOGIN_OUTLINED,
                            on_click=lambda _: on_register() if on_register else on_login(),
                            style=ft.ButtonStyle(
                                bgcolor=P("primary"),
                                color=P("white"),
                                shape=ft.RoundedRectangleBorder(radius=12),
                                elevation=0,
                            ),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=10,
                ),
            ],
            spacing=18,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=P("surface"),
        border=ft.Border(top=ft.BorderSide(1, P("border")), bottom=ft.BorderSide(1, P("border"))),
        padding=ft.Padding.symmetric(vertical=section_pad_y, horizontal=section_pad_x),
    )

    final_cta = ft.Container(
        content=ft.Column([
            ft.Text("Modernize operations. Scale with confidence.", color=P("text"), size=_title_size(page, 32), weight=ft.FontWeight.W_600, text_align=ft.TextAlign.CENTER),
            ft.Text(
                f"Deploy {LANDING_PRODUCT} as your single source of truth—unifying finance, inventory, "
                "HR, and customer operations on a secure, scalable cloud ERP built for growing enterprises.",
                color=P("muted"), size=14, text_align=ft.TextAlign.CENTER),
            ft.Row([
                ft.Button(
                    primary_cta if allow_register else "Admin Managed",
                    icon=ft.Icons.SHOW_CHART,
                    on_click=lambda _: on_register() if on_register else None,
                    style=ft.ButtonStyle(bgcolor=P("primary"), color=P("white"), overlay_color=P("primary"), shape=ft.RoundedRectangleBorder(radius=12), elevation=0),
                    disabled=not allow_register,
                ),
                ft.OutlinedButton(
                    "Sign In",
                    icon=ft.Icons.LOGIN_OUTLINED,
                    on_click=lambda _: on_login(),
                    style=ft.ButtonStyle(side=ft.BorderSide(1, P("border")), color=P("text"), overlay_color=P("surface"), shape=ft.RoundedRectangleBorder(radius=12)),
                ),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
        ], spacing=14, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=P("surface"),
        border=ft.Border.all(1, P("border")),
        border_radius=18,
        padding=ft.Padding.symmetric(vertical=42, horizontal=28),
        margin=ft.Margin.only(left=section_pad_x, right=section_pad_x, bottom=30),
    )

    # Footer
    footer = ft.Container(
        content=ft.Column([
            ft.Row([
                brand_logo_widget(src=brand_logo_url, width=110, height=30, system=True),
                ft.Button(
                    primary_cta if allow_register else "Admin Managed",
                    on_click=lambda _: on_register() if on_register else None,
                    style=ft.ButtonStyle(
                        bgcolor=P("primary"), color=P("white"),
                        overlay_color=P("primary"),
                        shape=ft.RoundedRectangleBorder(radius=12),
                        elevation=0,
                    ),
                    disabled=not allow_register,
                ),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Divider(color=P("accent")),
            ft.ResponsiveRow(
                [
                    ft.Container(
                        col={"sm": 12, "md": 4},
                        content=ft.Column(
                            [
                                ft.Text(LANDING_PRODUCT, color=P("text"), size=13, weight=ft.FontWeight.W_600),
                                ft.Text(LANDING_TAGLINE, color=P("muted"), size=11),
                            ],
                            spacing=4,
                        ),
                    ),
                    ft.Container(
                        col={"sm": 12, "md": 4},
                        content=ft.Column(
                            [
                                ft.Text("Contact", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                                ft.Text(sales_email, color=P("muted"), size=11),
                                ft.Text(support_email, color=P("muted"), size=11),
                                ft.Text(brand_contact, color=P("muted"), size=11),
                            ],
                            spacing=4,
                        ),
                    ),
                    ft.Container(
                        col={"sm": 12, "md": 4},
                        content=ft.Column(
                            [
                                ft.Text("Office", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                                ft.Text(office_address, color=P("muted"), size=11),
                                ft.Text(brand_footer, color=P("muted"), size=11),
                            ],
                            spacing=4,
                        ),
                    ),
                ],
                spacing=12,
                run_spacing=12,
            ),
            ft.Text(f"© {current_year} {LANDING_PRODUCT}. All rights reserved.", color=P("muted"), size=11),
        ], spacing=12),
        bgcolor=P("surface"),
        border=ft.Border(top=ft.BorderSide(1, P("border"))),
        padding=ft.Padding.symmetric(vertical=24, horizontal=section_pad_x),
    )

    # Single-scroll enterprise narrative.
    def _on_landing_scroll(e: ft.OnScrollEvent):
        max_extent = float(getattr(e, "max_scroll_extent", 0.0) or 0.0)
        scroll_meta["max_extent"] = max_extent
        pixels = float(getattr(e, "pixels", 0.0) or 0.0)
        ratio = (pixels / max_extent) if max_extent > 0 else 0.0
        # Tuned thresholds to align nav highlight with visual section centers.
        if ratio < 0.20:
            key = "products_anchor"
        elif ratio < 0.43:
            key = "partners_anchor"
        elif ratio < 0.64:
            key = "features_anchor"
        elif ratio < 0.84:
            key = "pricing_anchor"
        elif ratio < 0.93:
            key = "customer_anchor"
        else:
            key = "contact_anchor"
        if key != nav_state["active"]:
            nav_state["active"] = key
            _apply_nav_active()

    # Sticky top nav (Kilimax-style): nav stays fixed; only content below scrolls.
    scroll_body = ft.Column(
        controls=[
            hero,
            products_anchor,
            product_suite,
            partners_anchor,
            integrations_block,
            features_anchor,
            features,
            pricing_anchor,
            pricing,
            customer_anchor,
            testimonials,
            faq,
            contact_anchor,
            contact_section,
            final_cta,
            footer,
        ],
        spacing=0,
        scroll=ft.ScrollMode.AUTO,
        on_scroll=_on_landing_scroll,
        expand=True,
    )
    landing_ref["control"] = scroll_body
    landing_root = ft.Column(
        controls=[
            nav,
            ft.Container(content=scroll_body, expand=True, clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
        ],
        spacing=0,
        expand=True,
    )
    _apply_nav_active()
    return landing_root
