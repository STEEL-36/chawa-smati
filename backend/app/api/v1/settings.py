"""Settings / branding API."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import os

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth, require_module
from backend.app.deps import get_claim_routing_service, get_logo_service
from services.services import AuthService, ClaimRoutingService, CompanyLogoService
from utils.org_settings import get_org_setting, set_org_setting

router = APIRouter(prefix="/settings", tags=["settings"])


class BrandingIn(BaseModel):
    brand_name: str = ""
    legal_name: str = ""
    tax_id: str = ""
    tagline: str = ""
    industry: str = "other"
    accent_color: str = "#2C3E9A"
    secondary_color: str = "#2563EB"
    logo_url: str = ""
    favicon_url: str = ""
    contact: str = ""
    support_email: str = ""
    website_domain: str = ""
    invoice_address: str = ""
    footer_text: str = ""


def _is_restaurant_workspace(auth: AuthService) -> bool:
    profile = auth.current_profile
    biz = (getattr(profile, "business_type", "") or "").strip().lower() if profile else ""
    return biz in ("restaurant / food", "restaurant", "food", "food service")


def _sync_restaurant_branding(org_id: int, branding: dict) -> None:
    os.makedirs("uploads", exist_ok=True)
    path = os.path.join("uploads", f"restaurant_ops_org_{org_id}.json")
    store: dict = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            store = json.load(f) or {}
    store["branding"] = branding
    with open(path, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2)


class ProfileIn(BaseModel):
    business_name: str | None = None
    business_type: str | None = None
    currency: str | None = None
    timezone: str | None = None
    vat_percent: float | None = None
    default_invoice_due_days: int | None = None


class ClaimRouteIn(BaseModel):
    from_role: str
    to_role: str


class LogoFromSessionIn(BaseModel):
    session_id: int
    token: str


@router.get("/branding")
def get_branding(auth: Annotated[AuthService, Depends(require_module("settings"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace selected")
    from utils.app_branding import load_org_branding_raw

    # Flet settings_view: org settings, else restaurant / legacy store.
    data = get_org_setting(oid, "branding") or {}
    if not any(str(v or "").strip() for v in data.values()):
        data = {k: v for k, v in load_org_branding_raw(oid).items() if v}
    return data or {}


@router.put("/branding")
def update_branding(
    body: BrandingIn,
    auth: Annotated[AuthService, Depends(require_module("settings"))],
):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace selected")
    existing = get_org_setting(oid, "branding") or {}
    data = {**existing, **body.model_dump()}
    set_org_setting(oid, "branding", data)
    if _is_restaurant_workspace(auth):
        _sync_restaurant_branding(oid, data)
    return data


@router.put("/profile")
def update_profile(
    body: ProfileIn,
    auth: Annotated[AuthService, Depends(require_module("settings"))],
):
    try:
        return auth.save_profile(
            business_name=body.business_name,
            business_type=body.business_type,
            currency=body.currency,
            timezone=body.timezone,
            vat_percent=body.vat_percent,
            default_invoice_due_days=body.default_invoice_due_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _logo_payload(logo: Any) -> dict:
    """Serialize CompanyLogo with a browser-reachable preview_url (Flet Image src parity)."""
    if not logo:
        return {}
    from utils.app_branding import company_logo_preview_url

    stored = getattr(logo, "stored_path", "") or ""
    return {
        "id": getattr(logo, "id", None),
        "organization_id": getattr(logo, "organization_id", None),
        "file_name": getattr(logo, "file_name", "") or "",
        "stored_path": stored,
        "preview_url": company_logo_preview_url(stored),
        "created_at": getattr(logo, "created_at", None),
    }


@router.get("/logo")
def get_logo(svc: Annotated[CompanyLogoService, Depends(get_logo_service)]):
    try:
        return _logo_payload(svc.get_logo())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/logo/from-session")
def save_logo_from_session(
    body: LogoFromSessionIn,
    svc: Annotated[CompanyLogoService, Depends(get_logo_service)],
):
    try:
        return _logo_payload(svc.save_logo_from_session(body.session_id, token=body.token))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/profile")
def get_profile(auth: Annotated[AuthService, Depends(require_module("settings"))]):
    profile = auth.current_profile
    if not profile:
        return {}
    return {
        "business_name": profile.business_name,
        "business_type": profile.business_type,
        "currency": profile.currency,
        "timezone": profile.timezone,
        "vat_percent": profile.vat_percent,
        "default_invoice_due_days": profile.default_invoice_due_days,
    }


@router.get("/claim-routing")
def get_claim_routing(
    _: Annotated[AuthService, Depends(require_module("settings"))],
    svc: Annotated[ClaimRoutingService, Depends(get_claim_routing_service)],
):
    """Flet Settings / Admin Portal configures claim routing."""
    return api_call(svc.get_all)


@router.post("/claim-routing")
def set_routing(
    body: ClaimRouteIn,
    _: Annotated[AuthService, Depends(require_module("settings"))],
    svc: Annotated[ClaimRoutingService, Depends(get_claim_routing_service)],
):
    try:
        return svc.set_routing(body.from_role, body.to_role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
