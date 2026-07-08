"""HMAC-signed download URLs for private local storage objects."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from urllib.parse import quote


def _secret() -> bytes:
    raw = (
        os.getenv("DOWNLOAD_SIGNING_SECRET")
        or os.getenv("BIZTRACK_SECRET_KEY")
        or os.getenv("SECRET_KEY")
        or ""
    ).strip()
    if not raw:
        if (os.getenv("BIZTRACK_ENV") or "").strip().lower() in {"prod", "production"}:
            raise RuntimeError(
                "DOWNLOAD_SIGNING_SECRET (or BIZTRACK_SECRET_KEY) required in production."
            )
        raw = "dev-only-download-signing-change-me"
    return raw.encode("utf-8")


def sign_storage_key(key: str, *, expires_in: int = 3600) -> tuple[str, int]:
    norm = (key or "").replace("\\", "/").lstrip("/")
    exp = int(time.time()) + max(60, int(expires_in))
    msg = f"{norm}:{exp}".encode("utf-8")
    sig = hmac.new(_secret(), msg, hashlib.sha256).hexdigest()
    return sig, exp


def verify_storage_key(key: str, sig: str, exp: int) -> bool:
    if not key or not sig or not exp:
        return False
    if int(exp) < int(time.time()):
        return False
    norm = key.replace("\\", "/").lstrip("/")
    msg = f"{norm}:{int(exp)}".encode("utf-8")
    expected = hmac.new(_secret(), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, (sig or "").strip())


def signed_download_url(key: str, *, expires_in: int = 3600) -> str:
    norm = key.replace("\\", "/").lstrip("/")
    sig, exp = sign_storage_key(norm, expires_in=expires_in)
    base = (os.getenv("PUBLIC_APP_URL") or "").strip().rstrip("/")
    if not base:
        port = os.getenv("PORT") or os.getenv("BIZTRACK_PORT") or "8080"
        base = f"http://127.0.0.1:{port}"
    qkey = quote(norm, safe="/")
    return f"{base}/api/v1/uploads/file/{qkey}?sig={sig}&exp={exp}"
