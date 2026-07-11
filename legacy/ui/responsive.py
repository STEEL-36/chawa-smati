"""Viewport breakpoints and layout helpers for phone, tablet, and desktop."""

from __future__ import annotations

from typing import Any

# Industry-standard breakpoints (CSS / Material Design aligned).
PHONE_MAX = 599
TABLET_MAX = 1023

SHELL_SIDEBAR_WIDTH = 220
SHELL_RAIL_WIDTH = 72
SHELL_PHONE_PADDING = 12
SHELL_TABLET_PADDING = 16
SHELL_DESKTOP_PADDING = 20


def viewport_width(page: Any) -> int:
    w = getattr(page, "width", None)
    if w is None:
        return 0
    try:
        return int(w)
    except (TypeError, ValueError):
        return 0


def layout_tier(page: Any) -> str:
    """Return ``phone``, ``tablet``, or ``desktop`` for the current viewport."""
    w = viewport_width(page)
    if w <= 0:
        # Viewport not measured yet — avoid picking phone shell too early on web.
        return "desktop"
    if w <= PHONE_MAX:
        return "phone"
    if w <= TABLET_MAX:
        return "tablet"
    return "desktop"


def content_padding(page: Any) -> int:
    tier = layout_tier(page)
    if tier == "phone":
        return SHELL_PHONE_PADDING
    if tier == "tablet":
        return SHELL_TABLET_PADDING
    return SHELL_DESKTOP_PADDING


def responsive_card_width(page: Any, *, max_width: int = 480, min_width: int = 280) -> int:
    w = viewport_width(page)
    if w <= 0:
        return max_width
    return max(min_width, min(w - 32, max_width))


def is_compact_layout(page: Any) -> bool:
    return layout_tier(page) in ("phone", "tablet")
