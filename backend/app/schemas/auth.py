"""Auth request/response schemas."""

from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field

from backend.app.schemas.common import TokenPair, UserOut, WorkspaceProfileOut


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    mfa_code: str = ""


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8)
    confirm: str = Field(min_length=8)


class RefreshIn(BaseModel):
    refresh_token: str


class LoginOut(BaseModel):
    tokens: TokenPair
    user: UserOut
    organization_id: int | None = None
    has_workspace: bool
    requires_onboarding: bool


class CreateWorkspaceIn(BaseModel):
    business_name: str = Field(min_length=1, max_length=200)
    business_type: str = "Other"
    currency: str = "TZS"
    timezone: str = "UTC"
    vat_percent: float = 18.0
    default_invoice_due_days: int = 30
    # Adaptive workspace (optional). Omitted → no workspace key written (legacy parity).
    workspace_mode: str | None = None
    industry: str | None = None
    inventory_mode: str | None = None


class SwitchOrgIn(BaseModel):
    organization_id: int


class MfaEnrollOut(BaseModel):
    secret: str
    provisioning_uri: str


class MfaVerifyIn(BaseModel):
    code: str


class MfaDisableIn(BaseModel):
    password: str
    code: str = ""


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=8)
    confirm: str = Field(min_length=8)


class ForgotPasswordOut(BaseModel):
    message: str
    reset_token: str | None = None  # dev only — omitted in production


class AuthMeOut(BaseModel):
    user: UserOut
    organization_id: int | None
    profile: WorkspaceProfileOut | None
    organizations: list[dict]
    role: str = ""
    allowed_modules: list[str] = []
    # Flet shell branding (main.py _org_branding) — company logo + accent
    branding: dict = {}
