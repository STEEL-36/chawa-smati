"""Upload size limits (industry-standard guardrails)."""

from __future__ import annotations

import os

_MB = 1024 * 1024

LOGO_MAX_BYTES = int(os.getenv("UPLOAD_MAX_LOGO_MB", "5")) * _MB
DOCUMENT_MAX_BYTES = int(os.getenv("UPLOAD_MAX_DOCUMENT_MB", "25")) * _MB
EXPORT_MAX_BYTES = int(os.getenv("UPLOAD_MAX_EXPORT_MB", "50")) * _MB
IMAGE_MAX_BYTES = int(os.getenv("UPLOAD_MAX_IMAGE_MB", "10")) * _MB


def _fmt_mb(n: int) -> str:
    return f"{n // _MB} MB"


def check_size(data: bytes, limit: int, label: str = "File") -> None:
    if not data:
        raise ValueError(f"{label} is empty.")
    if len(data) > limit:
        raise ValueError(f"{label} exceeds maximum size ({_fmt_mb(limit)}).")


def check_path_size(path: str, limit: int, label: str = "File") -> None:
    if not path or not os.path.isfile(path):
        raise ValueError(f"{label} not found.")
    size = os.path.getsize(path)
    if size > limit:
        raise ValueError(f"{label} exceeds maximum size ({_fmt_mb(limit)}).")
