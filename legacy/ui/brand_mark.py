"""Chawa Smati logo and fallback brand mark."""

from __future__ import annotations

import base64
import os

import flet as ft

from ui.theme_state import get_mode
from utils.app_branding import APP_LOGO, APP_BRAND_BLUE, resolve_ui_logo_url

# Change this to "a", "b", or "c" to switch legacy SVG glyph globally.
BRAND_MARK_VARIANT = "a"

_LOGO_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets",
    "chawa_smati_logo.png",
)
_data_uri_cache: str | None = None


def clear_logo_cache() -> None:
    global _data_uri_cache
    _data_uri_cache = None
    if hasattr(_system_logo_data_uri, "_mtime"):
        delattr(_system_logo_data_uri, "_mtime")


def _system_logo_data_uri() -> str:
    global _data_uri_cache
    try:
        mtime = os.path.getmtime(_LOGO_PATH)
    except OSError:
        mtime = None
    if _data_uri_cache is not None and getattr(_system_logo_data_uri, "_mtime", None) == mtime:
        return _data_uri_cache
    try:
        with open(_LOGO_PATH, "rb") as fh:
            raw = fh.read()
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            mime = "image/png"
        elif raw[:2] == b"\xff\xd8":
            mime = "image/jpeg"
        else:
            mime = "image/png"
        b64 = base64.b64encode(raw).decode("ascii")
        _data_uri_cache = f"data:{mime};base64,{b64}"
        _system_logo_data_uri._mtime = mtime
    except OSError:
        _data_uri_cache = ""
    return _data_uri_cache


def brand_mark_src(*, micro: bool = False, mode: str | None = None) -> str:
    theme_mode = (mode or get_mode() or "dark").strip().lower()
    if micro:
        suffix = "micro"
    else:
        suffix = "light" if theme_mode == "light" else "dark"
    return f"/assets/brand_mark_{BRAND_MARK_VARIANT}_{suffix}.svg"


def brand_mark_icon(*, color: str, size: int = 20) -> ft.Control:
    """Legacy fallback glyph when no logo image is available."""
    box_size = max(12, int(size * 0.86))
    chart_size = max(8, int(size * 0.42))
    badge_size = max(10, int(size * 0.44))
    return ft.Stack(
        controls=[
            ft.Icon(ft.Icons.INVENTORY_2_OUTLINED, color=color, size=box_size),
            ft.Container(
                right=0.5,
                bottom=0.5,
                width=badge_size,
                height=badge_size,
                border_radius=badge_size / 2,
                bgcolor="#00000022",
                alignment=ft.Alignment(0, 0),
                content=ft.Icon(ft.Icons.TRENDING_UP, color=color, size=chart_size),
            ),
        ],
        width=size,
        height=size,
    )


def brand_logo(
    *,
    src: str | None = None,
    width: int | float = 120,
    height: int | float = 36,
    fallback_color: str = APP_BRAND_BLUE,
    fallback_size: int = 22,
    system: bool = False,
) -> ft.Control:
    """Official Chawa Smati wordmark, or legacy icon fallback."""
    if system:
        logo = _system_logo_data_uri() or APP_LOGO
    else:
        logo = resolve_ui_logo_url(src or APP_LOGO)
        if logo == APP_LOGO:
            logo = _system_logo_data_uri() or logo
    if logo:
        return ft.Image(
            src=logo,
            width=width,
            height=height,
            fit=ft.BoxFit.CONTAIN,
            gapless_playback=True,
        )
    return brand_mark_icon(color=fallback_color, size=fallback_size)
