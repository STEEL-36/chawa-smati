"""Filesystem path containment — prevent path traversal."""

from __future__ import annotations

import os


def safe_join_root(root: str, key: str) -> str:
    """Resolve key under root; raise ValueError if path escapes root."""
    root_abs = os.path.abspath(root or ".")
    norm = (key or "").replace("\\", "/").lstrip("/")
    if not norm or norm.endswith("/") or ".." in norm.split("/"):
        raise ValueError("Invalid storage path.")
    candidate = os.path.abspath(os.path.join(root_abs, *norm.split("/")))
    try:
        common = os.path.commonpath([root_abs, candidate])
    except ValueError:
        raise ValueError("Invalid storage path.") from None
    if common != root_abs:
        raise ValueError("Invalid storage path.")
    return candidate


def safe_resolve_under_root(root: str, path: str) -> str | None:
    """Return absolute path if it exists under root, else None."""
    root_abs = os.path.abspath(root or ".")
    raw = (path or "").strip()
    if not raw:
        return None
    if not os.path.isabs(raw):
        raw = os.path.abspath(os.path.join(root_abs, raw.replace("\\", "/").lstrip("/")))
    else:
        raw = os.path.abspath(raw)
    try:
        if os.path.commonpath([root_abs, raw]) != root_abs:
            return None
    except ValueError:
        return None
    return raw if os.path.isfile(raw) else None
