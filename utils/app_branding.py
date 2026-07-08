"""Product branding — user-facing system name and version."""

from __future__ import annotations

import os

APP_NAME = "Chawa Smati"
APP_TAGLINE = "Workspace Operations Platform"
APP_VERSION = "0.1.0"
APP_LOGO = "/assets/chawa_smati_logo.png"
APP_BRAND_BLUE = "#2C3E9A"
APP_BRAND_ORANGE = "#F16E22"

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_branding() -> dict:
    return {
        "brand_name": APP_NAME,
        "tagline": APP_TAGLINE,
        "logo_url": APP_LOGO,
        "accent_color": APP_BRAND_BLUE,
        "invoice_address": (os.getenv("CHAWA_OFFICE_ADDRESS") or "Dar es Salaam, Tanzania").strip(),
        "contact": (os.getenv("CHAWA_SUPPORT_PHONE") or "+255 758 000 000").strip(),
        "tax_id": "",
        "support_email": (os.getenv("CHAWA_SUPPORT_EMAIL") or "support@chawasmati.com").strip(),
        "sales_email": (os.getenv("CHAWA_SALES_EMAIL") or "sales@chawasmati.com").strip(),
        "footer_text": (os.getenv("CHAWA_OFFICE_HOURS") or "Mon–Fri, 8:00 AM – 6:00 PM EAT").strip(),
    }


def resolve_ui_logo_url(url: str | None, *, fallback: str | None = None) -> str:
    """
    Convert stored logo paths to browser-loadable URLs.
    Local disk paths (uploads\\..., C:\\...) do not work in Flet web — map or fall back.
    """
    fb = (fallback or APP_LOGO).strip()
    raw = (url or "").strip()
    if not raw:
        return fb
    if raw.startswith(("http://", "https://", "data:")):
        return raw
    norm = raw.replace("\\", "/")
    if norm.startswith("/assets/") or norm.startswith("/uploads/"):
        return norm
    if norm.startswith("assets/"):
        return "/" + norm
    if norm.startswith("s3://"):
        try:
            from utils.storage import get_storage, key_from_stored_uri

            return get_storage().public_url(key_from_stored_uri(norm))
        except Exception:
            return fb
    lower = norm.lower()
    if "uploads/" in lower:
        idx = lower.index("uploads/")
        rel = norm[idx:].replace("//", "/")
        local = os.path.join(_ROOT, rel.replace("/", os.sep))
        if os.path.isfile(local):
            try:
                from utils.download_signing import signed_download_url

                return signed_download_url(rel.lstrip("/"))
            except Exception:
                return fb
        return fb
    if os.path.isabs(norm) and os.path.isfile(norm):
        rel = os.path.relpath(norm, _ROOT).replace("\\", "/")
        if rel.lower().startswith("uploads/"):
            return "/" + rel
        if rel.lower().startswith("assets/"):
            return "/" + rel
    return fb


def merge_branding(branding: dict | None) -> dict:
    """Org/workspace branding over system defaults (empty fields keep defaults)."""
    out = default_branding()
    if branding:
        for key, value in branding.items():
            if value is not None and str(value).strip():
                out[key] = str(value).strip()
    out["logo_url"] = resolve_ui_logo_url(out.get("logo_url"))
    return out
