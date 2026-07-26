"""Product branding — user-facing system name and version."""

from __future__ import annotations

import json
import os

APP_NAME = "TibaERP"
APP_TAGLINE = "Workspace Operations Platform"
APP_VERSION = "0.1.0"
APP_LOGO = "/assets/tibaerp_logo.png"
APP_BRAND_BLUE = "#283E8C"
APP_BRAND_ORANGE = "#F1732D"

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_BRAND_KEYS = (
    "brand_name",
    "legal_name",
    "tagline",
    "accent_color",
    "logo_url",
    "contact",
    "support_email",
    "tax_id",
    "invoice_address",
    "footer_text",
)


def default_branding() -> dict:
    return {
        "brand_name": APP_NAME,
        "tagline": APP_TAGLINE,
        "logo_url": APP_LOGO,
        "accent_color": APP_BRAND_BLUE,
        "invoice_address": (os.getenv("TIBAERP_OFFICE_ADDRESS") or os.getenv("CHAWA_OFFICE_ADDRESS") or "Dar es Salaam, Tanzania").strip(),
        "contact": (os.getenv("TIBAERP_SUPPORT_PHONE") or os.getenv("CHAWA_SUPPORT_PHONE") or "+255 758 000 000").strip(),
        "tax_id": "",
        "support_email": (os.getenv("TIBAERP_SUPPORT_EMAIL") or os.getenv("CHAWA_SUPPORT_EMAIL") or "support@tibaerp.com").strip(),
        "sales_email": (os.getenv("TIBAERP_SALES_EMAIL") or os.getenv("CHAWA_SALES_EMAIL") or "sales@tibaerp.com").strip(),
        "footer_text": (os.getenv("TIBAERP_OFFICE_HOURS") or os.getenv("CHAWA_OFFICE_HOURS") or "Mon–Fri, 8:00 AM – 6:00 PM EAT").strip(),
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
            # Uploads are not public StaticFiles — use signed download URLs.
            try:
                from utils.download_signing import signed_download_url

                return signed_download_url(rel.lstrip("/"))
            except Exception:
                return fb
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


def _empty_brand() -> dict:
    return {k: "" for k in _BRAND_KEYS}


def _normalize_brand_dict(raw: dict | None) -> dict:
    b = raw or {}
    return {
        "brand_name": str(b.get("brand_name") or "").strip(),
        "legal_name": str(b.get("legal_name") or "").strip(),
        "tagline": str(b.get("tagline") or "").strip(),
        "accent_color": str(b.get("accent_color") or "").strip(),
        "logo_url": str(b.get("logo_url") or "").strip(),
        "contact": str(b.get("contact") or "").strip(),
        "support_email": str(b.get("support_email") or "").strip(),
        "tax_id": str(b.get("tax_id") or b.get("tin") or "").strip(),
        "invoice_address": str(b.get("invoice_address") or "").strip(),
        "footer_text": str(b.get("footer_text") or "").strip(),
    }


def restaurant_branding(org_id: int | None) -> dict:
    """Flet ``_restaurant_branding`` — legacy restaurant_ops JSON branding."""
    if not org_id:
        return _empty_brand()
    path = os.path.join("uploads", f"restaurant_ops_org_{org_id}.json")
    if not os.path.isfile(path):
        return _empty_brand()
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh) or {}
        return _normalize_brand_dict(data.get("branding") or {})
    except Exception:
        return _empty_brand()


def load_org_branding_raw(org_id: int | None) -> dict:
    """
    Flet ``_org_branding`` without logo URL resolution.
    Org settings first; empty → restaurant store fallback. Company logo path
    is applied by callers (local path for PDF, preview URL for UI).
    """
    from utils.org_settings import get_org_setting

    raw = get_org_setting(org_id, "branding") if org_id else None
    brand = _normalize_brand_dict(raw)
    if not any(brand.values()):
        brand = restaurant_branding(org_id)
    return brand


def company_logo_preview_url(stored_path: str | None) -> str:
    """Browser-loadable URL for an uploaded company logo (empty if unavailable)."""
    raw = (stored_path or "").strip()
    if not raw:
        return ""
    try:
        from utils.storage import get_storage, key_from_stored_uri, resolve_stored_path

        local = resolve_stored_path(raw)
        key = key_from_stored_uri(local or raw)
        if key:
            url = get_storage().public_url(key)
            if url:
                return url
    except Exception:
        pass
    return resolve_ui_logo_url(raw, fallback="")


def org_branding_for_docs(org_id: int | None) -> dict:
    """
    Workspace branding for invoice/document PDFs (Flet ``_org_branding`` parity).

    Admin → Company Logo upload overrides branding ``logo_url``. For ReportLab,
    prefer a local filesystem path (not a browser URL).
    Does not force system APP_NAME into brand_name — callers use profile name.
    """
    from utils.storage import resolve_stored_path
    from services.services import CompanyLogoService

    brand = load_org_branding_raw(org_id)
    # Keep org fields; only fill accent default for PDF styling.
    if not brand.get("accent_color"):
        brand["accent_color"] = APP_BRAND_BLUE

    uploaded = CompanyLogoService.stored_path_for_org(org_id) if org_id else ""
    if uploaded:
        brand["logo_url"] = uploaded
        return brand

    logo = (brand.get("logo_url") or "").strip()
    if logo and not logo.lower().startswith(("http://", "https://", "data:")):
        local = resolve_stored_path(logo)
        if local and os.path.isfile(local):
            brand["logo_url"] = local
            return brand
        if logo.startswith("/assets/") or logo.startswith("assets/"):
            return brand
    if logo:
        brand["logo_url"] = resolve_ui_logo_url(logo, fallback="")
    else:
        brand["logo_url"] = ""
    return brand


def org_branding_for_ui(org_id: int | None) -> dict:
    """
    Flet ``_org_branding`` for browser UI (sidebar, public menu, previews).

    Does not fill system defaults for brand_name (shell uses profile business_name).
    Company Logo upload wins. System wordmark is cleared for the shell mark.
    """
    from utils.storage import resolve_stored_path
    from services.services import CompanyLogoService

    brand = load_org_branding_raw(org_id)

    uploaded = CompanyLogoService.stored_path_for_org(org_id) if org_id else ""
    if uploaded:
        logo_ui = company_logo_preview_url(uploaded)
    elif brand.get("logo_url"):
        local = resolve_stored_path(brand["logo_url"])
        logo_ui = resolve_ui_logo_url(local or brand["logo_url"], fallback="")
    else:
        logo_ui = ""

    if logo_ui in ("", APP_LOGO, "/assets/tibaerp_logo.png", "/assets/chawa_smati_logo.png"):
        logo_ui = ""

    brand["logo_url"] = logo_ui
    if not brand.get("accent_color"):
        brand["accent_color"] = APP_BRAND_BLUE
    return brand
