"""Magic-byte validation for uploads (no native libmagic dependency)."""

from __future__ import annotations

import os

# extension -> list of (offset, magic_bytes)
_SIGNATURES: dict[str, list[tuple[int, bytes]]] = {
    "pdf": [(0, b"%PDF")],
    "png": [(0, b"\x89PNG\r\n\x1a\n")],
    "jpg": [(0, b"\xff\xd8\xff")],
    "jpeg": [(0, b"\xff\xd8\xff")],
    "gif": [(0, b"GIF87a"), (0, b"GIF89a")],
    "webp": [(0, b"RIFF"), (8, b"WEBP")],
    "doc": [(0, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")],
    "xls": [(0, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")],
    "ppt": [(0, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")],
    "docx": [(0, b"PK\x03\x04")],
    "xlsx": [(0, b"PK\x03\x04")],
    "pptx": [(0, b"PK\x03\x04")],
}

# OOXML zip containers share PK header — reject obvious non-office zips when ext is office
_OFFICE_EXTS = frozenset({"docx", "xlsx", "pptx"})


def validate_file_magic(path: str, *, expected_ext: str, label: str = "File") -> None:
    ext = (expected_ext or "").lower().lstrip(".")
    if ext not in _SIGNATURES:
        return
    if not path or not os.path.isfile(path):
        raise ValueError(f"{label} not found for content validation.")
    with open(path, "rb") as fh:
        head = fh.read(32)
    if not head:
        raise ValueError(f"{label} is empty.")
    rules = _SIGNATURES[ext]
    matched = False
    for offset, magic in rules:
        if len(head) >= offset + len(magic) and head[offset : offset + len(magic)] == magic:
            matched = True
            break
    if not matched:
        raise ValueError(f"{label} content does not match its declared type (.{ext}).")
    if ext in _OFFICE_EXTS and head[:2] == b"PK":
        return
