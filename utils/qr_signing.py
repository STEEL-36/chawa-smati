"""HMAC-signed tokens for public restaurant QR order links."""

from __future__ import annotations

import hashlib
import hmac
import os
import time


def _secret() -> bytes:
    raw = (
        os.getenv("QR_SIGNING_SECRET")
        or os.getenv("DOWNLOAD_SIGNING_SECRET")
        or os.getenv("BIZTRACK_SECRET_KEY")
        or ""
    ).strip()
    if not raw:
        if (os.getenv("BIZTRACK_ENV") or "").strip().lower() in {"prod", "production"}:
            raise RuntimeError(
                "QR_SIGNING_SECRET (or BIZTRACK_SECRET_KEY) required in production."
            )
        raw = "dev-only-qr-signing-change-me"
    return raw.encode("utf-8")


def sign_restaurant_table(org_id: int, table_slug: str, *, expires_in: int = 0) -> str:
    """Return URL-safe token. expires_in=0 means no expiry (table QR on wall)."""
    slug = (table_slug or "").strip()
    if not slug:
        raise ValueError("Table identifier required.")
    exp = int(time.time()) + max(0, int(expires_in)) if expires_in else 0
    msg = f"{int(org_id)}:{slug}:{exp}".encode("utf-8")
    return hmac.new(_secret(), msg, hashlib.sha256).hexdigest()


def verify_restaurant_table(org_id: int, table_slug: str, token: str, *, exp: int = 0) -> bool:
    if not token:
        return False
    exp = int(exp or 0)
    if exp and exp < int(time.time()):
        return False
    slug = (table_slug or "").strip()
    msg = f"{int(org_id)}:{slug}:{exp}".encode("utf-8")
    expected = hmac.new(_secret(), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, (token or "").strip())


def restaurant_order_path(org_id: int, table_slug: str, *, expires_in: int = 0) -> str:
    slug = (table_slug or "").strip()
    exp = int(time.time()) + max(0, int(expires_in)) if expires_in else 0
    sig = sign_restaurant_table(org_id, slug, expires_in=expires_in)
    if exp:
        return f"restaurant-order/{org_id}/{slug}/{sig}?exp={exp}"
    return f"restaurant-order/{org_id}/{slug}/{sig}"
