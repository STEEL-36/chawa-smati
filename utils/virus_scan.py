"""Optional ClamAV virus scanning for uploaded files."""

from __future__ import annotations

import os
import socket
from typing import Literal

ScanResult = Literal["clean", "infected", "skipped", "error"]

_CLAMAV_HOST = (os.getenv("CLAMAV_HOST") or "").strip()
_CLAMAV_PORT = int(os.getenv("CLAMAV_PORT", "3310"))
_SCAN_ENABLED = os.getenv("VIRUS_SCAN_ENABLED", "auto").strip().lower()


def virus_scan_enabled() -> bool:
    if _SCAN_ENABLED in {"0", "false", "no", "off"}:
        return False
    if _SCAN_ENABLED in {"1", "true", "yes", "on"}:
        return True
    return bool(_CLAMAV_HOST)


def scan_strict_mode() -> bool:
    """
    When true, skipped/error scans reject the upload.
    Explicit VIRUS_SCAN_STRICT wins. Otherwise production only enforces
    when scanning is actually enabled (ClamAV configured) — local Docker
    sets BIZTRACK_ENV=production without ClamAV and must still accept logos.
    """
    flag = (os.getenv("VIRUS_SCAN_STRICT") or "").strip().lower()
    if flag in {"1", "true", "yes", "on"}:
        return True
    if flag in {"0", "false", "no", "off"}:
        return False
    if (os.getenv("BIZTRACK_ENV") or "").strip().lower() not in {"prod", "production"}:
        return False
    return virus_scan_enabled()


def scan_file(path: str) -> tuple[ScanResult, str]:
    """
    Scan a local file with ClamAV INSTREAM protocol.
    Returns (status, detail_message).
    """
    if not virus_scan_enabled():
        return "skipped", "Virus scan disabled"
    if not path or not os.path.isfile(path):
        return "error", "File not found for scan"

    host = _CLAMAV_HOST or "127.0.0.1"
    try:
        with socket.create_connection((host, _CLAMAV_PORT), timeout=30) as sock:
            sock.sendall(b"zINSTREAM\0")
            with open(path, "rb") as fh:
                while True:
                    chunk = fh.read(64 * 1024)
                    if not chunk:
                        break
                    sock.sendall(len(chunk).to_bytes(4, "big") + chunk)
            sock.sendall(b"\0\0\0\0")
            sock.shutdown(socket.SHUT_WR)
            response = sock.recv(4096).decode("utf-8", errors="replace").strip()
    except OSError as exc:
        return "error", f"ClamAV unavailable: {exc}"

    upper = response.upper()
    if "FOUND" in upper:
        return "infected", response
    if "OK" in upper or "STREAM: OK" in upper:
        return "clean", response
    return "error", response or "Unknown ClamAV response"
