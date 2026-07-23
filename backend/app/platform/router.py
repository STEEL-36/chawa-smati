"""Platform control plane API routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.app.platform.dependencies import (
    PlatformAuth,
    get_current_platform_auth,
    require_platform_roles,
)
from backend.app.platform.command_center import (
    PlatformAnalyticsService,
    PlatformBackupService,
    PlatformBillingCommandService,
    PlatformCommandDashboardService,
    PlatformImpersonationCommandService,
    PlatformPlanCommandService,
    PlatformSecurityService,
    PlatformSystemService,
    PlatformTenantCommandService,
    PlatformUserCommandService,
)
from backend.app.platform.services import (
    PlatformAuditService,
    PlatformAuthService,
    PlatformBillingService,
    PlatformImpersonationService,
    PlatformPlanService,
    PlatformSupportService,
    PlatformTenantService,
    PlatformUserService,
)

router = APIRouter(prefix="/platform", tags=["platform"])


class PlatformLoginIn(BaseModel):
    email: str
    password: str
    mfa_code: str = ""


class PlatformRefreshIn(BaseModel):
    refresh_token: str


class PlatformResetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=8)
    confirm: str = Field(min_length=8)


class TenantStatusIn(BaseModel):
    status: str


class TenantPlanIn(BaseModel):
    plan_id: int


class UserPasswordIn(BaseModel):
    new_password: str = Field(min_length=8)


class PlanUpsertIn(BaseModel):
    code: str
    name: str
    max_users: int = 5
    max_storage_mb: int = 5120
    max_branches: int = 1
    max_employees: int = 50
    max_reports: int = 10
    price_monthly: float = 0
    is_active: bool = True
    enabled_modules: list[str] = Field(default_factory=list)


class TenantCreateIn(BaseModel):
    business_name: str
    admin_email: str
    admin_password: str = Field(min_length=8)
    admin_name: str
    plan_code: str = "starter"


class TenantLockIn(BaseModel):
    locked: bool


class AdminPasswordIn(BaseModel):
    new_password: str = Field(min_length=8)


class ExtendSubscriptionIn(BaseModel):
    days: int = 30


class CreditIn(BaseModel):
    subscription_id: int
    amount: float
    notes: str = ""


class PaymentCreateIn(BaseModel):
    subscription_id: int
    amount: float
    currency: str = "USD"
    notes: str = ""


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


@router.post("/auth/login")
def platform_login(body: PlatformLoginIn, request: Request):
    svc = PlatformAuthService()
    try:
        return svc.login(
            body.email,
            body.password,
            mfa_code=body.mfa_code,
            ip_address=_client_ip(request),
            user_agent=request.headers.get("user-agent", ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/auth/refresh")
def platform_refresh(body: PlatformRefreshIn):
    svc = PlatformAuthService()
    try:
        return svc.refresh(body.refresh_token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/auth/logout")
def platform_logout(
    request: Request,
    auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)],
):
    PlatformAuthService().logout(auth.user.id, auth.session_jti, ip_address=_client_ip(request))
    return {"message": "Logged out"}


@router.post("/auth/reset-password")
def platform_reset_password(body: PlatformResetPasswordIn):
    svc = PlatformAuthService()
    try:
        svc.apply_reset(body.token, body.password, body.confirm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Password updated"}


@router.get("/auth/me")
def platform_me(auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)]):
    u = auth.user
    return {
        "user": {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "platform_role": u.platform_role,
            "mfa_enabled": u.mfa_enabled,
        },
        "role": u.platform_role,
    }


@router.get("/dashboard")
def platform_dashboard(
    _auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)],
):
    return PlatformCommandDashboardService().get_dashboard()


@router.get("/tenants")
def list_tenants(
    _auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)],
    q: str = "",
    status: str = "",
    plan: str = "",
    limit: int = 100,
    offset: int = 0,
):
    return PlatformTenantService().list_tenants(q=q, status=status, plan_code=plan, limit=limit, offset=offset)


@router.get("/tenants/{tenant_id}")
def get_tenant(
    tenant_id: int,
    _auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)],
):
    try:
        return PlatformTenantService().get_tenant(tenant_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/tenants/{tenant_id}/status")
def update_tenant_status(
    tenant_id: int,
    body: TenantStatusIn,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    try:
        return PlatformTenantService().update_status(
            tenant_id, body.status, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/tenants/{tenant_id}/plan")
def update_tenant_plan(
    tenant_id: int,
    body: TenantPlanIn,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    try:
        return PlatformTenantService().update_plan(
            tenant_id, body.plan_id, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/tenants/{tenant_id}")
def delete_tenant(
    tenant_id: int,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner"))],
):
    try:
        PlatformTenantService().delete_tenant(
            tenant_id, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"message": "Tenant cancelled"}


@router.get("/users")
def list_platform_users(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
    q: str = "",
    tenant_id: int | None = None,
    admin_only: bool = False,
    limit: int = 100,
    offset: int = 0,
):
    return PlatformUserService().list_users(
        q=q, tenant_id=tenant_id, admin_only=admin_only, limit=limit, offset=offset
    )


@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id: int,
    body: UserPasswordIn,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    try:
        PlatformUserService().reset_password(
            user_id, body.new_password, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Password updated"}


@router.post("/users/{user_id}/deactivate")
def deactivate_user(
    user_id: int,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    try:
        PlatformUserService().deactivate_user(
            user_id, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"message": "User deactivated"}


@router.post("/users/{user_id}/force-logout")
def force_logout_user(
    user_id: int,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    PlatformUserService().force_logout_user(
        user_id, platform_user_id=auth.user.id, ip_address=_client_ip(request)
    )
    return {"message": "Force logout recorded"}


@router.get("/plans")
def list_plans(_auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)]):
    return PlatformPlanService().list_plans()


@router.post("/plans")
def create_plan(
    body: PlanUpsertIn,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    return PlatformPlanService().upsert_plan(None, body.model_dump())


@router.patch("/plans/{plan_id}")
def update_plan(
    plan_id: int,
    body: PlanUpsertIn,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    return PlatformPlanService().upsert_plan(plan_id, body.model_dump())


@router.get("/subscriptions")
def list_subscriptions(_auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)]):
    return PlatformBillingService().list_billing()["subscriptions"]


@router.get("/billing")
def billing_overview(_auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))]):
    return PlatformBillingService().list_billing()


@router.post("/billing/payments")
def create_payment(
    body: PaymentCreateIn,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    try:
        return PlatformBillingService().create_payment(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/billing/payments/{payment_id}/approve")
def approve_payment(
    payment_id: int,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    try:
        return PlatformBillingService().approve_payment(
            payment_id, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/support")
def support(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    return PlatformSupportService().overview()


@router.get("/support/overview")
def support_overview(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    return PlatformSupportService().overview()


@router.get("/support/audit-logs")
def support_audit_logs(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
    limit: int = 100,
):
    return PlatformSupportService().audit_logs(limit=limit)


@router.post("/tenants/{tenant_id}/impersonate")
def impersonate_tenant(
    tenant_id: int,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner"))],
):
    try:
        return PlatformImpersonationService().start(
            tenant_id, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/impersonation/end")
def end_impersonation(
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner"))],
):
    PlatformImpersonationService().end(auth.user.id, ip_address=_client_ip(request))
    return {"message": "Impersonation ended"}


@router.get("/audit")
def platform_audit(
    _auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)],
    limit: int = 100,
    action: str = "",
    tenant_id: int | None = None,
    from_date: str = "",
    to_date: str = "",
):
    if tenant_id:
        return PlatformTenantCommandService().tenant_audit_trail(tenant_id, limit=limit)
    logs = PlatformAuditService().list_logs(limit=limit, action=action)
    return logs


# ── Command Center: Tenants ───────────────────────────────────────────────────

@router.post("/tenants")
def create_tenant(
    body: TenantCreateIn,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    try:
        return PlatformTenantCommandService().create_tenant(
            business_name=body.business_name,
            admin_email=body.admin_email,
            admin_password=body.admin_password,
            admin_name=body.admin_name,
            plan_code=body.plan_code,
            platform_user_id=auth.user.id,
            ip_address=_client_ip(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/tenants/{tenant_id}/lock")
def lock_tenant(
    tenant_id: int,
    body: TenantLockIn,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    try:
        return PlatformTenantCommandService().set_locked(
            tenant_id, body.locked, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/tenants/{tenant_id}/reset-admin-password")
def reset_tenant_admin_password(
    tenant_id: int,
    body: AdminPasswordIn,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    try:
        return PlatformTenantCommandService().reset_admin_password(
            tenant_id, body.new_password, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tenants/{tenant_id}/audit")
def tenant_audit_trail(
    tenant_id: int,
    _auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)],
    limit: int = 100,
):
    return PlatformTenantCommandService().tenant_audit_trail(tenant_id, limit=limit)


# ── Command Center: Users ───────────────────────────────────────────────────

@router.post("/users/{user_id}/enable")
def enable_user(
    user_id: int,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    try:
        PlatformUserCommandService().enable_user(
            user_id, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"message": "User enabled"}


@router.get("/users/{user_id}/login-history")
def user_login_history(
    user_id: int,
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
    limit: int = 50,
):
    return PlatformUserCommandService().login_history(user_id, limit=limit)


# ── Command Center: Plans & modules ───────────────────────────────────────────

@router.get("/modules")
def module_catalog(_auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)]):
    return PlatformPlanCommandService().module_catalog()


@router.delete("/plans/{plan_id}")
def delete_plan(
    plan_id: int,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    try:
        PlatformPlanCommandService().delete_plan(
            plan_id, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Plan deleted"}


# ── Command Center: Billing ─────────────────────────────────────────────────

@router.get("/billing/summary")
def billing_summary(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    return PlatformBillingCommandService().revenue_summary()


@router.post("/billing/subscriptions/{subscription_id}/extend")
def extend_subscription(
    subscription_id: int,
    body: ExtendSubscriptionIn,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    try:
        return PlatformBillingCommandService().extend_subscription(
            subscription_id, body.days, platform_user_id=auth.user.id, ip_address=_client_ip(request)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/billing/credits")
def issue_credit(
    body: CreditIn,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_billing"))],
):
    try:
        return PlatformBillingCommandService().issue_credit(
            subscription_id=body.subscription_id,
            amount=body.amount,
            notes=body.notes,
            platform_user_id=auth.user.id,
            ip_address=_client_ip(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ── Command Center: Security ──────────────────────────────────────────────────

@router.get("/security")
def security_overview(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    return PlatformSecurityService().overview()


@router.post("/security/users/{platform_user_id}/revoke-sessions")
def revoke_platform_sessions(
    platform_user_id: int,
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner"))],
):
    count = PlatformSecurityService().revoke_platform_sessions(
        platform_user_id, actor_id=auth.user.id, ip_address=_client_ip(request)
    )
    return {"message": "Sessions revoked", "count": count}


# ── Command Center: Analytics ─────────────────────────────────────────────────

@router.get("/analytics")
def platform_analytics(
    _auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)],
):
    return PlatformAnalyticsService().get_analytics()


# ── Command Center: Backups ───────────────────────────────────────────────────

@router.get("/backups")
def backup_status(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner"))],
):
    svc = PlatformBackupService()
    return {"status": svc.status(), "metadata": svc.list_metadata()}


@router.post("/backups")
def create_backup(
    request: Request,
    auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner"))],
):
    return PlatformBackupService().create_backup(
        platform_user_id=auth.user.id, ip_address=_client_ip(request)
    )


# ── Command Center: System monitoring ─────────────────────────────────────────

@router.get("/system")
def system_monitor(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner", "platform_support"))],
):
    return PlatformSystemService().monitor()


# ── Command Center: Impersonation log ───────────────────────────────────────

@router.get("/impersonation")
def impersonation_sessions(
    _auth: Annotated[PlatformAuth, Depends(require_platform_roles("platform_owner"))],
    limit: int = 100,
):
    return PlatformImpersonationCommandService().list_sessions(limit=limit)
