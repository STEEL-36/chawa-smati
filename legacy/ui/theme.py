# ── Chawa Smati Theme — light + professional dark (shadcn / zinc) ─────────────
from datetime import date as _date, datetime as _datetime
import flet as ft

from utils.app_branding import APP_BRAND_BLUE, APP_BRAND_ORANGE

# Logo brand colors — royal blue (chawa) + orange (smati)
PRIMARY = APP_BRAND_BLUE
BRAND_ORANGE = APP_BRAND_ORANGE
GREEN    = "#059669"
RED      = "#DC2626"
AMBER    = "#D97706"
BLUE     = "#2563EB"

# ── Dark palette — layered zinc surfaces (Linear / Vercel style) ──────────────
D_BG       = "#09090B"
D_SURFACE  = "#141416"
D_CARD     = "#18181B"
D_BORDER   = "#2E2E33"
D_ACCENT   = "#232326"
D_TEXT     = "#F4F4F5"
D_MUTED    = "#A1A1AA"
D_NAV      = "#0F0F10"
D_INPUT_TEXT = "#FAFAFA"
D_LABEL    = "#D4D4D8"
D_PRIMARY  = "#7B93E8"   # lighter logo blue — readable on dark
D_BRAND_ORANGE = "#FF8C4A"

# ── Light palette (default) — soft gray canvas, white cards ───────────────────
L_BG      = "#F8FAFC"
L_SURFACE = "#FFFFFF"
L_CARD    = "#FFFFFF"
L_BORDER  = "#E2E8F0"
L_ACCENT  = "#F1F5F9"
L_TEXT    = "#0F172A"
L_MUTED   = "#64748B"
L_NAV     = "#FFFFFF"
L_INPUT_TEXT = "#0F172A"
L_LABEL      = "#475569"

WHITE = "#FFFFFF"
BLACK = "#111827"
RADIUS_SM = 8
RADIUS_MD = 12
RADIUS_LG = 16
_BRAND_PRIMARY_OVERRIDE: str | None = None

STATUS_COLORS = {
    "Draft":     AMBER,
    "Confirmed": BLUE,
    "Paid":      GREEN,
    "Cancelled": RED,
    "pending":   AMBER,
    "approved":  GREEN,
    "rejected":  RED,
    "active":    GREEN,
    "inactive":  RED,
}


def status_color(s: str) -> str:
    return STATUS_COLORS.get(s, L_MUTED)


def _mode():
    try:
        from ui.theme_state import get_mode
        return get_mode()
    except Exception:
        return "light"


def P(key: str) -> str:
    """Get current-theme colour by key."""
    dark = dict(
        bg=D_BG, surface=D_SURFACE, card=D_CARD,
        border=D_BORDER, accent=D_ACCENT,
        text=D_TEXT, muted=D_MUTED, nav=D_NAV,
        input_text=D_INPUT_TEXT, label=D_LABEL,
        primary=D_PRIMARY, green="#34D399", red="#F87171",
        amber="#FBBF24", blue="#60A5FA",
        brand_orange=D_BRAND_ORANGE,
        white=WHITE, on_accent=BLACK,
    )
    light = dict(
        bg=L_BG, surface=L_SURFACE, card=L_CARD,
        border=L_BORDER, accent=L_ACCENT,
        text=L_TEXT, muted=L_MUTED, nav=L_NAV,
        input_text=L_INPUT_TEXT, label=L_LABEL,
        primary=PRIMARY, green=GREEN, red=RED,
        amber=AMBER, blue=BLUE,
        brand_orange=BRAND_ORANGE,
        white=WHITE, on_accent=BLACK,
    )
    palette = (dark if _mode() == "dark" else light)
    if key == "primary" and _BRAND_PRIMARY_OVERRIDE:
        return _BRAND_PRIMARY_OVERRIDE
    return palette.get(key, WHITE)


def set_brand_primary(color: str | None) -> None:
    global _BRAND_PRIMARY_OVERRIDE
    c = (color or "").strip()
    if not c:
        _BRAND_PRIMARY_OVERRIDE = None
        return
    if not c.startswith("#"):
        c = f"#{c}"
    if len(c) not in (4, 7):
        _BRAND_PRIMARY_OVERRIDE = None
        return
    _BRAND_PRIMARY_OVERRIDE = c


def _card_shadow():
    """Elevation: none on light web; soft lift on professional dark."""
    if _mode() == "dark":
        return [
            ft.BoxShadow(
                spread_radius=0,
                blur_radius=10,
                color="#00000080",
                offset=ft.Offset(0, 2),
            ),
            ft.BoxShadow(
                spread_radius=0,
                blur_radius=1,
                color="#FFFFFF08",
                offset=ft.Offset(0, 1),
            ),
        ]
    return []


def _soft_tint(hex_color: str, alpha: str = "18") -> str:
    """Return #RRGGBBAA soft tint for badges/chips on light backgrounds."""
    c = (hex_color or "").strip()
    if not c.startswith("#"):
        c = f"#{c}"
    if len(c) == 4:
        c = f"#{c[1]*2}{c[2]*2}{c[3]*2}"
    if len(c) != 7:
        return f"{PRIMARY}18"
    return f"{c}{alpha}"


# ── Widgets (theme-aware) ─────────────────────────────────────────────────────

def field(label, hint="", password=False,
          keyboard=ft.KeyboardType.TEXT,
          icon=None, value="", expand=True,
          width=None) -> ft.TextField:
    kw = dict(
        label=label, hint_text=hint, value=value,
        password=password, can_reveal_password=password,
        keyboard_type=keyboard, prefix_icon=icon,
        color=P("input_text"),
        label_style=ft.TextStyle(color=P("label")),
        hint_style=ft.TextStyle(color=P("muted")),
        bgcolor=P("surface"),
        border_color=P("border"),
        focused_border_color=P("primary"),
        border_radius=RADIUS_MD, height=48, expand=expand,
    )
    if width:
        kw["width"] = width
        kw["expand"] = False
    return ft.TextField(**kw)


def dropdown(label, options, expand=True,
             width=None, value=None) -> ft.Dropdown:
    kw = dict(
        label=label,
        options=[ft.DropdownOption(o) for o in options],
        color=P("input_text"),
        label_style=ft.TextStyle(color=P("label")),
        bgcolor=P("surface"),
        border_color=P("border"),
        focused_border_color=P("primary"),
        border_radius=RADIUS_MD, expand=expand,
    )
    if value is not None:
        kw["value"] = value
    if width:
        kw["width"] = width
        kw["expand"] = False
    return ft.Dropdown(**kw)


def themed_dd(label, options, value=None,
              expand=True, width=None) -> ft.Dropdown:
    """Dropdown with full theme support."""
    return dropdown(label, options, expand=expand,
                    width=width, value=value)


def themed_dropdown(*args, **kwargs) -> ft.Dropdown:
    """Create a Dropdown with readable defaults for both dark and light themes."""
    if "on_change" in kwargs and "on_select" not in kwargs:
        kwargs["on_select"] = kwargs.pop("on_change")
    dd = ft.Dropdown(*args, **kwargs)
    dd.color = dd.color or P("text")
    dd.text_style = dd.text_style or ft.TextStyle(color=P("text"))
    dd.label_style = dd.label_style or ft.TextStyle(color=P("label"))
    dd.hint_style = dd.hint_style or ft.TextStyle(color=P("muted"))
    dd.bgcolor = dd.bgcolor or P("surface")
    dd.border_color = dd.border_color or P("border")
    dd.focused_border_color = dd.focused_border_color or P("primary")
    dd.border_radius = getattr(dd, "border_radius", None) or RADIUS_MD
    dd.menu_style = dd.menu_style or ft.MenuStyle(
        bgcolor=P("surface"),
        side=ft.BorderSide(1, P("border")),
    )
    try:
        for opt in dd.options or []:
            if getattr(opt, "style", None) is None:
                opt.style = ft.ButtonStyle(color=P("text"))
    except Exception:
        pass
    return dd


def date_field(
    page: ft.Page,
    label: str,
    value: str = "",
    *,
    width: int | None = 150,
    expand: bool = False,
    optional: bool = False,
) -> ft.TextField:
    """Readonly date input backed by native calendar picker."""
    tf = field(
        label=label,
        hint="Optional" if optional else "Select date",
        value=value,
        expand=expand,
        width=width,
    )
    tf.read_only = True

    def _to_iso(raw):
        if raw is None:
            return ""
        if isinstance(raw, _datetime):
            if raw.tzinfo is not None:
                try:
                    return raw.astimezone().date().isoformat()
                except Exception:
                    pass
            return raw.date().isoformat()
        if isinstance(raw, _date):
            return raw.isoformat()
        try:
            return str(raw)
        except Exception:
            return ""

    def _on_change(e):
        tf.value = _to_iso(getattr(e.control, "value", None))
        page.update()

    picker = ft.DatePicker(
        first_date=_date(2000, 1, 1),
        last_date=_date(2100, 12, 31),
        value=_date.today(),
        on_change=_on_change,
    )

    def _open_picker(_):
        if getattr(picker, "open", False):
            return
        try:
            picker.value = _date.fromisoformat(tf.value) if tf.value else _date.today()
        except Exception:
            picker.value = _date.today()
        page.show_dialog(picker)

    suffix_controls = []
    if optional:
        suffix_controls.append(
            ft.IconButton(
                icon=ft.Icons.CLOSE_OUTLINED,
                icon_color=P("muted"),
                tooltip="Clear date",
                on_click=lambda _: (setattr(tf, "value", ""), page.update()),
            )
        )
    suffix_controls.append(
        ft.IconButton(
            icon=ft.Icons.CALENDAR_MONTH_OUTLINED,
            icon_color=P("muted"),
            tooltip="Select date",
            on_click=_open_picker,
        )
    )
    tf.suffix = ft.Row(suffix_controls, tight=True, spacing=0)
    return tf


def btn_accent(label, on_click=None, icon=None,
                expand=False) -> ft.Button:
    """Secondary CTA — logo orange (smati)."""
    return ft.Button(
        label, icon=icon, on_click=on_click, expand=expand, height=42,
        style=ft.ButtonStyle(
            bgcolor=P("brand_orange"),
            color=WHITE,
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            elevation=0,
        ),
    )


def btn_primary(label, on_click=None, icon=None,
                expand=False, color=None) -> ft.ElevatedButton:
    return ft.Button(
        label, icon=icon, on_click=on_click, expand=expand, height=42,
        style=ft.ButtonStyle(
            bgcolor=color or P("primary"),
            color=WHITE,
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            elevation=0,
        ),
    )


def btn_outline(label, on_click=None,
                color=None) -> ft.OutlinedButton:
    c = color or P("text")
    return ft.OutlinedButton(
        label, on_click=on_click, height=42,
        style=ft.ButtonStyle(
            side=ft.BorderSide(1, P("border")),
            color=c,
            bgcolor=P("surface"),
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
        ),
    )


def btn_ghost(label, on_click=None,
              color=None) -> ft.TextButton:
    return ft.TextButton(
        label, on_click=on_click,
        style=ft.ButtonStyle(color=color or P("muted")),
    )


def card(content, padding=20, *, expand: bool = False) -> ft.Container:
    """Elevated white card — default surface for module sections."""
    return ft.Container(
        content=content,
        bgcolor=P("card"),
        border=ft.Border.all(1, P("border")),
        border_radius=RADIUS_LG,
        padding=ft.Padding.all(padding),
        shadow=_card_shadow(),
        expand=expand,
    )


def panel(content, padding=16, *, expand: bool = False, radius: int | None = None) -> ft.Container:
    """Flat bordered panel (lists/forms) — same look, no shadow."""
    return ft.Container(
        content=content,
        bgcolor=P("card"),
        border=ft.Border.all(1, P("border")),
        border_radius=radius if radius is not None else RADIUS_LG,
        padding=ft.Padding.all(padding),
        expand=expand,
    )


def soft_chip(label: str, color: str | None = None) -> ft.Container:
    """Compact tinted chip for statuses/tags on light SaaS surfaces."""
    return status_badge(label, color=color)


def section_title(t, subtitle=None) -> ft.Control:
    """
    Backward compatible:
    - section_title("Title") -> Text
    - section_title("Title", "Subtitle") -> Column(Text, Text)
    """
    title = ft.Text(t, color=P("text"), size=22, weight=ft.FontWeight.W_600)
    if not subtitle:
        return title
    return ft.Column(
        [
            title,
            ft.Text(str(subtitle), color=P("muted"), size=13),
        ],
        spacing=4,
    )


def divider() -> ft.Divider:
    return ft.Divider(height=1, color=P("border"))


def table_header(cells: list[ft.Control]) -> ft.Container:
    """Consistent table/list header shell for data-heavy screens."""
    return ft.Container(
        content=ft.Row(cells, spacing=8),
        bgcolor=P("accent"),
        border=ft.Border.all(1, P("border")),
        border_radius=RADIUS_MD,
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
    )


def popup_menu_item(label: str, on_click=None) -> ft.PopupMenuItem:
    """Flet-compatible popup menu item across versions."""
    return ft.PopupMenuItem(content=ft.Text(label), on_click=on_click)


def popup_menu_button(icon: str, tooltip: str, items: list[ft.PopupMenuItem]) -> ft.PopupMenuButton:
    """Shared popup menu button shell for consistent behavior/styling."""
    return ft.PopupMenuButton(icon=icon, tooltip=tooltip, items=items)


def status_badge(s, value=None, color=None) -> ft.Container:
    """
    Soft tinted pill badges (light SaaS) / solid in dark.
    - status_badge("approved")
    - status_badge("Pending Discounts", "3", AMBER)
    """
    c = color or status_color(s)
    label = str(s) if value is None else f"{s}: {value}"
    if _mode() == "dark":
        return ft.Container(
            content=ft.Text(label, color=WHITE, size=11,
                            weight=ft.FontWeight.W_600),
            bgcolor=c, border_radius=999,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        )
    return ft.Container(
        content=ft.Text(label, color=c, size=11,
                        weight=ft.FontWeight.W_600),
        bgcolor=_soft_tint(c, "18"),
        border=ft.Border.all(1, _soft_tint(c, "40")),
        border_radius=999,
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
    )


def tab_btn(label, active, on_click) -> ft.Container:
    return ft.Container(
        content=ft.Text(
            label,
            color=P("primary") if active else P("muted"),
            size=13,
            weight=ft.FontWeight.W_600 if active
            else ft.FontWeight.NORMAL,
        ),
        border=ft.border.only(
            bottom=ft.BorderSide(2, P("primary") if active
                                 else "transparent")),
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        on_click=on_click,
    )


def page_header(title, subtitle=None) -> ft.Column:
    controls = [
        ft.Text(title, color=P("text"), size=24,
                weight=ft.FontWeight.W_600),
    ]
    if subtitle:
        controls.append(
            ft.Text(subtitle, color=P("muted"), size=14))
    return ft.Column(controls, spacing=4)


def info_row(label, value, value_color=None) -> ft.Row:
    return ft.Row([
        ft.Text(label + ":", color=P("muted"), size=13, width=140),
        ft.Text(str(value), color=value_color or P("text"),
                size=13, weight=ft.FontWeight.W_500),
    ], spacing=8)


# Legacy aliases kept for backward compatibility
D_TEXT_ALIAS = property(lambda _: P("text"))


def sync_page_theme(page: ft.Page) -> None:
    """Apply current light/dark mode to Flet page chrome."""
    dark = _mode() == "dark"
    page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
    page.bgcolor = P("bg")
