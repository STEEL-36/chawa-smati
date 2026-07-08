"""Image resize and thumbnail generation for uploads."""

from __future__ import annotations

import io
import os
from typing import BinaryIO

_THUMB_MAX = int(os.getenv("UPLOAD_THUMB_MAX_PX", "320"))
_LOGO_MAX = int(os.getenv("UPLOAD_LOGO_MAX_PX", "512"))

_IMAGE_EXTS = frozenset({"png", "jpg", "jpeg", "webp"})


def is_image_filename(filename: str) -> bool:
    ext = os.path.splitext((filename or "").strip())[1].lower().lstrip(".")
    return ext in _IMAGE_EXTS


def _open_image(data: bytes):
    from PIL import Image

    return Image.open(io.BytesIO(data))


def resize_image_bytes(
    data: bytes,
    *,
    max_px: int = _LOGO_MAX,
    output_format: str | None = None,
) -> tuple[bytes, str]:
    """Resize in-memory image; returns (bytes, content_type)."""
    img = _open_image(data)
    img.load()
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.mode else "RGB")
    img.thumbnail((max_px, max_px))
    fmt = (output_format or (img.format or "PNG")).upper()
    if fmt == "JPG":
        fmt = "JPEG"
    buf = io.BytesIO()
    save_kw: dict = {}
    if fmt == "JPEG" and img.mode == "RGBA":
        img = img.convert("RGB")
    if fmt in {"JPEG", "WEBP"}:
        save_kw["quality"] = 85
    img.save(buf, format=fmt, **save_kw)
    ct = "image/jpeg" if fmt == "JPEG" else f"image/{fmt.lower()}"
    return buf.getvalue(), ct


def generate_thumbnail_bytes(data: bytes) -> tuple[bytes, str]:
    return resize_image_bytes(data, max_px=_THUMB_MAX, output_format="WEBP")


def generate_thumbnail_file(source_path: str) -> tuple[bytes, str]:
    with open(source_path, "rb") as fh:
        return generate_thumbnail_bytes(fh.read())
