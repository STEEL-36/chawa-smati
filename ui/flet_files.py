"""
Flet web/mobile: FilePicker pick results often have path=None; save_file needs src_bytes.
"""

from __future__ import annotations

import base64
import csv
import io
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Optional

import flet as ft  # type: ignore


async def launch_html_print_window(page: Any, html: str) -> None:
    """
    Open HTML and run its embedded print script (e.g. window.print()).

    Desktop/native: write a temp ``.html`` and open ``file://…`` (same idea as invoice PDF).
    Popup windows often show ``about:blank`` for ``data:`` URLs in embedded Chromium.

    Web / mobile: use a base64 ``data:`` URL; prefer a normal **new tab**
    (``UrlTarget.BLANK``) instead of a popup when the API allows it.
    """
    # Mirrors invoice print: desktop opens real files reliably; web needs bytes/URLs.
    if not pick_needs_file_bytes(page):
        fd, path = tempfile.mkstemp(suffix=".html", prefix="biztrack_print_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(html)
            uri = Path(os.path.abspath(path)).as_uri()
            await page.launch_url(uri)
        except Exception:
            try:
                os.unlink(path)
            except OSError:
                pass
            raise
        return

    b64 = base64.b64encode(html.encode("utf-8")).decode("ascii")
    url = f"data:text/html;charset=utf-8;base64,{b64}"
    ut = getattr(ft, "UrlTarget", None)
    blank = getattr(ut, "BLANK", None) if ut is not None else None
    if blank is not None:
        await page.launch_url(
            url,
            web_popup_window=False,
            web_popup_window_name=blank,
        )
    else:
        await page.launch_url(url, web_popup_window=True)


def pick_needs_file_bytes(page: Any) -> bool:
    plat = getattr(page, "platform", None)
    return bool(getattr(page, "web", False)) or bool(
        plat and getattr(plat, "is_mobile", lambda: False)()
    )


def save_file_needs_src_bytes(page: Any) -> bool:
    return pick_needs_file_bytes(page)


async def save_file_to_user(
    page: Any,
    *legacy_positional_bytes: Any,
    dialog_title: str,
    file_name: str,
    disk_source_path: Optional[str] = None,
    source_bytes: Optional[bytes] = None,
) -> bool:
    """
    Desktop: pick destination path, then copy from disk_source_path to path.
    Web/mobile: pass file bytes to FilePicker.save_file (browser download).
    Returns True if the operation completed without user cancel.

    For backwards compatibility, a single extra positional after ``page`` is
    treated as in-memory file bytes (same as ``source_bytes=``). Prefer keyword
    ``source_bytes=`` in new code.
    """
    if legacy_positional_bytes:
        if len(legacy_positional_bytes) > 1:
            raise TypeError(
                "save_file_to_user() accepts at most one positional argument after page; "
                "use source_bytes= for file contents."
            )
        only = legacy_positional_bytes[0]
        if source_bytes is not None:
            raise TypeError("Pass file bytes either positionally (legacy) or as source_bytes=, not both.")
        if isinstance(only, (bytes, bytearray, memoryview)):
            source_bytes = bytes(only)
        else:
            raise TypeError(
                "Optional positional after page must be bytes; use source_bytes= keyword instead."
            )

    needs_bytes = save_file_needs_src_bytes(page)
    payload = source_bytes
    if needs_bytes and payload is None and disk_source_path:
        with open(disk_source_path, "rb") as fh:
            payload = fh.read()
    if needs_bytes:
        if not payload:
            return False
        # Web/mobile: triggers browser download; return value is not reliable (see Flet docs examples).
        await ft.FilePicker().save_file(
            dialog_title=dialog_title,
            file_name=file_name,
            src_bytes=payload,
        )
        return True
    path = await ft.FilePicker().save_file(
        dialog_title=dialog_title,
        file_name=file_name,
    )
    if not path or not disk_source_path:
        return False
    shutil.copy2(disk_source_path, path)
    return True


def csv_rows_to_bytes(rows: list) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    for row in rows:
        w.writerow(row)
    return buf.getvalue().encode("utf-8")
