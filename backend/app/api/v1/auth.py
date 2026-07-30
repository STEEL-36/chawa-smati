"""Authentication API — wraps legacy AuthService with JWT."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.auth.dependencies import get_current_auth
from backend.app.auth.jwt import create_access_token, create_refresh_token, verify_token
from backend.app.auth.session import hydrate_auth
from backend.app.schemas.auth import (
    AuthMeOut,
    CreateWorkspaceIn,
    ForgotPasswordIn,
    ForgotPasswordOut,
    LoginIn,
    LoginOut,
    MfaDisableIn,
    MfaEnrollOut,
    MfaVerifyIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    SwitchOrgIn,
)
from backend.app.auth.password_reset import (
    apply_password_reset,
    create_password_reset_token,
    verify_password_reset_token,
)
from backend.app.core.config import get_settings
from backend.app.schemas.common import TokenPair, UserOut, WorkspaceProfileOut, user_to_out
from database.db import UserRow, get_session
from services.services import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _tokens_for(auth: AuthService) -> TokenPair:
    user = auth.current_user
    return TokenPair(
        access_token=create_access_token(
            sub=user.email,
            user_id=user.id,
            org_id=auth.organization_id,
            role=user.role,
        ),
        refresh_token=create_refresh_token(
            sub=user.email,
            user_id=user.id,
            org_id=auth.organization_id,
        ),
    )


def _profile_out(auth: AuthService) -> WorkspaceProfileOut | None:
    p = auth.current_profile
    if not p:
        return None
    return WorkspaceProfileOut(
        business_name=p.business_name,
        business_type=p.business_type,
        currency=p.currency,
        timezone=getattr(p, "timezone", "UTC"),
        vat_percent=p.vat_percent,
        default_invoice_due_days=getattr(p, "default_invoice_due_days", 30),
    )


@router.post("/register", response_model=LoginOut)
def register(body: RegisterIn):
    auth = AuthService()
    try:
        user = auth.register(body.full_name, body.email, body.password, body.confirm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return LoginOut(
        tokens=_tokens_for(auth),
        user=user_to_out(user),
        organization_id=auth.organization_id,
        has_workspace=auth.has_profile,
        requires_onboarding=not auth.has_profile,
    )


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn):
    auth = AuthService()
    try:
        user = auth.login(body.email, body.password, mfa_code=body.mfa_code)
    except ValueError as exc:
        msg = str(exc).lower()
        code = 401 if (
            "password" in msg
            or "mfa" in msg
            or "suspended" in msg
            or "inactive" in msg
        ) else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return LoginOut(
        tokens=_tokens_for(auth),
        user=user_to_out(user),
        organization_id=auth.organization_id,
        has_workspace=auth.has_profile,
        requires_onboarding=not auth.has_profile,
    )


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshIn):
    try:
        payload = verify_token(body.refresh_token, expected_type="refresh")
        auth = hydrate_auth(user_id=int(payload["uid"]), org_id=payload.get("oid"))
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    user = auth.current_user
    return TokenPair(
        access_token=create_access_token(
            sub=user.email,
            user_id=user.id,
            org_id=auth.organization_id,
            role=user.role,
        ),
        refresh_token=create_refresh_token(
            sub=user.email,
            user_id=user.id,
            org_id=auth.organization_id,
        ),
    )


@router.get("/me", response_model=AuthMeOut)
def me(auth: Annotated[AuthService, Depends(get_current_auth)]):
    from utils.app_branding import org_branding_for_ui

    orgs = [
        {"id": oid, "name": name, "role": role}
        for oid, name, role in auth.list_my_organizations()
    ]
    branding = org_branding_for_ui(auth.organization_id) if auth.organization_id else {}
    return AuthMeOut(
        user=user_to_out(auth.current_user),
        organization_id=auth.organization_id,
        profile=_profile_out(auth),
        organizations=orgs,
        role=auth.current_user.role if auth.current_user else "",
        allowed_modules=list(auth.current_user.allowed_modules) if auth.current_user else [],
        branding=branding,
    )


@router.post("/logout")
def logout(auth: Annotated[AuthService, Depends(get_current_auth)]):
    auth.logout()
    return {"message": "Logged out"}


@router.post("/workspace", response_model=AuthMeOut)
def create_workspace(body: CreateWorkspaceIn, auth: Annotated[AuthService, Depends(get_current_auth)]):
    try:
        auth.create_workspace(
            body.business_name,
            body.business_type,
            body.currency,
            body.vat_percent,
            timezone=body.timezone,
            default_invoice_due_days=body.default_invoice_due_days,
            workspace_mode=body.workspace_mode,
            industry=body.industry,
            inventory_mode=body.inventory_mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return me(auth)


@router.post("/switch-organization", response_model=LoginOut)
def switch_organization(body: SwitchOrgIn, auth: Annotated[AuthService, Depends(get_current_auth)]):
    try:
        auth.switch_organization(body.organization_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    user = auth.current_user
    return LoginOut(
        tokens=_tokens_for(auth),
        user=user_to_out(user),
        organization_id=auth.organization_id,
        has_workspace=True,
        requires_onboarding=False,
    )


@router.get("/mfa/status")
def mfa_status(auth: Annotated[AuthService, Depends(get_current_auth)]):
    try:
        return auth.mfa_status()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/mfa/enroll", response_model=MfaEnrollOut)
def mfa_enroll(auth: Annotated[AuthService, Depends(get_current_auth)]):
    try:
        data = auth.begin_mfa_enrollment()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return MfaEnrollOut(**data)


@router.post("/mfa/verify")
def mfa_verify(body: MfaVerifyIn, auth: Annotated[AuthService, Depends(get_current_auth)]):
    try:
        auth.complete_mfa_enrollment(body.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "MFA enabled"}


@router.post("/mfa/disable")
def mfa_disable(body: MfaDisableIn, auth: Annotated[AuthService, Depends(get_current_auth)]):
    try:
        auth.disable_mfa(body.password, body.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "MFA disabled"}


@router.post("/forgot-password", response_model=ForgotPasswordOut)
def forgot_password(body: ForgotPasswordIn):
    """Request a password reset link. Always returns success to prevent email enumeration."""
    settings = get_settings()
    token: str | None = None
    with get_session() as db:
        row = db.query(UserRow).filter_by(email=body.email.strip().lower()).first()
        if row and row.is_active:
            token = create_password_reset_token(user_id=row.id, email=row.email)
    out = ForgotPasswordOut(message="If that email is registered, a reset link has been sent.")
    if token and settings.environment not in ("production", "prod"):
        out.reset_token = token
    return out


@router.post("/reset-password")
def reset_password(body: ResetPasswordIn):
    if body.password != body.confirm:
        raise HTTPException(status_code=400, detail="Passwords do not match.")
    try:
        payload = verify_password_reset_token(body.token)
        apply_password_reset(int(payload["uid"]), body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Password updated. You can sign in now."}
