"""SaaS control plane business logic."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from backend.app.auth.jwt import create_impersonation_access_token
from backend.app.platform.audit import platform_audit_log
from backend.app.platform.jwt import (
    create_platform_access_token,
    create_platform_password_reset_token,
    create_platform_refresh_token,
    verify_platform_password_reset_token,
    verify_platform_token,
)
from database.db import (
    TENANT_SAAS_STATUSES,
    AuditLogRow,
    OrganizationMemberRow,
    OrganizationRow,
    PaymentRow,
    PlanRow,
    PlatformAuditLogRow,
    PlatformImpersonationSessionRow,
    PlatformSessionRow,
    PlatformUserRow,
    SubscriptionRow,
    TenantBillingProfileRow,
    TenantStatusRow,
    TenantUsageRow,
    UserRow,
    get_session,
)
from services.services import _pw_hash, _pw_verify, _u_from_row, _validate_email, _validate_password_rules
from backend.app.platform.modules import modules_to_json, parse_enabled_modules
from utils.upload_quota import get_usage_bytes

try:
    import pyotp
except ImportError:
    pyotp = None


def _sync_tenant_usage(db, organization_id: int) -> TenantUsageRow:
    row = db.query(TenantUsageRow).filter_by(organization_id=organization_id).first()
    if not row:
        row = TenantUsageRow(organization_id=organization_id)
        db.add(row)
        db.flush()
    row.user_count = (
        db.query(OrganizationMemberRow)
        .filter_by(organization_id=organization_id, is_active=True)
        .count()
    )
    row.storage_bytes = get_usage_bytes(organization_id)
    row.updated_at = datetime.now()
    return row


class PlatformAuthService:
    def login(
        self,
        email: str,
        password: str,
        *,
        mfa_code: str = "",
        ip_address: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        email = _validate_email(email)
        with get_session() as db:
            user = db.query(PlatformUserRow).filter_by(email=email).first()
            if not user or not user.is_active or not _pw_verify(password, user.password_hash):
                raise ValueError("Invalid email or password.")
            if user.platform_role == "platform_owner" and user.mfa_enabled:
                if not pyotp:
                    raise ValueError("MFA is enabled but pyotp is not installed.")
                if not mfa_code.strip():
                    raise ValueError("MFA code required.")
                totp = pyotp.TOTP(user.mfa_secret)
                if not totp.verify(mfa_code.strip(), valid_window=1):
                    raise ValueError("Invalid MFA code.")
            access_jti = uuid.uuid4().hex
            refresh_jti = uuid.uuid4().hex
            expires_at = datetime.now() + timedelta(days=14)
            db.add(
                PlatformSessionRow(
                    platform_user_id=user.id,
                    access_jti=access_jti,
                    refresh_jti=refresh_jti,
                    expires_at=expires_at,
                    ip_address=ip_address,
                    user_agent=user_agent[:300],
                )
            )
            user.last_login_at = datetime.now()
            db.commit()
            platform_audit_log("platform.login", platform_user_id=user.id, ip_address=ip_address)
            return {
                "access_token": create_platform_access_token(
                    sub=user.email,
                    platform_user_id=user.id,
                    platform_role=user.platform_role,
                    jti=access_jti,
                ),
                "refresh_token": create_platform_refresh_token(
                    sub=user.email,
                    platform_user_id=user.id,
                    platform_role=user.platform_role,
                    jti=refresh_jti,
                ),
                "user": _platform_user_out(user),
            }

    def refresh(self, refresh_token: str) -> dict[str, str]:
        payload = verify_platform_token(refresh_token, expected_kind="refresh")
        user_id = int(payload["platform_user_id"])
        jti = payload.get("jti")
        with get_session() as db:
            user = db.get(PlatformUserRow, user_id)
            if not user or not user.is_active:
                raise ValueError("User not found or inactive.")
            if jti:
                session = (
                    db.query(PlatformSessionRow)
                    .filter_by(platform_user_id=user_id, refresh_jti=jti)
                    .first()
                )
                if session and session.revoked_at is not None:
                    raise ValueError("Session revoked.")
            access_jti = uuid.uuid4().hex
            email = user.email
            platform_role = user.platform_role
            uid = user.id
            db.add(
                PlatformSessionRow(
                    platform_user_id=uid,
                    access_jti=access_jti,
                    refresh_jti=jti or uuid.uuid4().hex,
                    expires_at=datetime.now() + timedelta(days=14),
                )
            )
            db.commit()
        return {
            "access_token": create_platform_access_token(
                sub=email,
                platform_user_id=uid,
                platform_role=platform_role,
                jti=access_jti,
            ),
            "refresh_token": refresh_token,
        }

    def logout(self, auth_user_id: int, access_jti: str | None, ip_address: str = "") -> None:
        with get_session() as db:
            if access_jti:
                session = (
                    db.query(PlatformSessionRow)
                    .filter_by(platform_user_id=auth_user_id, access_jti=access_jti)
                    .order_by(PlatformSessionRow.id.desc())
                    .first()
                )
                if session:
                    session.revoked_at = datetime.now()
                    db.commit()
        platform_audit_log("platform.logout", platform_user_id=auth_user_id, ip_address=ip_address)

    def create_reset_token(self, email: str) -> str | None:
        email = email.strip().lower()
        with get_session() as db:
            user = db.query(PlatformUserRow).filter_by(email=email).first()
            if not user or not user.is_active:
                return None
            return create_platform_password_reset_token(platform_user_id=user.id, email=user.email)

    def apply_reset(self, token: str, password: str, confirm: str) -> None:
        if password != confirm:
            raise ValueError("Passwords do not match.")
        payload = verify_platform_password_reset_token(token)
        _validate_password_rules(password)
        user_id = int(payload["platform_user_id"])
        with get_session() as db:
            user = db.get(PlatformUserRow, user_id)
            if not user or not user.is_active:
                raise ValueError("User not found.")
            user.password_hash = _pw_hash(password)
            db.commit()
        platform_audit_log("platform.password_reset", platform_user_id=user_id)


def _platform_user_out(user: PlatformUserRow) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "platform_role": user.platform_role,
        "is_active": user.is_active,
        "mfa_enabled": user.mfa_enabled,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


class PlatformTenantService:
    def list_tenants(
        self,
        *,
        q: str = "",
        status: str = "",
        plan_code: str = "",
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        with get_session() as db:
            query = (
                db.query(OrganizationRow, TenantStatusRow, SubscriptionRow, PlanRow, TenantUsageRow)
                .outerjoin(TenantStatusRow, TenantStatusRow.organization_id == OrganizationRow.id)
                .outerjoin(SubscriptionRow, SubscriptionRow.organization_id == OrganizationRow.id)
                .outerjoin(PlanRow, PlanRow.id == SubscriptionRow.plan_id)
                .outerjoin(TenantUsageRow, TenantUsageRow.organization_id == OrganizationRow.id)
            )
            if q.strip():
                like = f"%{q.strip().lower()}%"
                query = query.filter(
                    (OrganizationRow.name.ilike(like)) | (OrganizationRow.slug.ilike(like))
                )
            if status.strip():
                query = query.filter(TenantStatusRow.status == status.strip())
            if plan_code.strip():
                query = query.filter(PlanRow.code == plan_code.strip())
            total = query.count()
            rows = query.order_by(OrganizationRow.id.desc()).offset(offset).limit(limit).all()
            items = []
            for org, tstat, sub, plan, usage in rows:
                items.append(_tenant_summary(org, tstat, sub, plan, usage))
            return {"total": total, "items": items}

    def get_tenant(self, tenant_id: int) -> dict[str, Any]:
        with get_session() as db:
            org = db.get(OrganizationRow, tenant_id)
            if not org:
                raise ValueError("Tenant not found.")
            tstat = db.query(TenantStatusRow).filter_by(organization_id=tenant_id).first()
            sub = db.query(SubscriptionRow).filter_by(organization_id=tenant_id).first()
            plan = db.get(PlanRow, sub.plan_id) if sub else None
            usage = _sync_tenant_usage(db, tenant_id)
            billing = db.query(TenantBillingProfileRow).filter_by(organization_id=tenant_id).first()
            db.commit()
            admins = (
                db.query(UserRow, OrganizationMemberRow)
                .join(OrganizationMemberRow, OrganizationMemberRow.user_id == UserRow.id)
                .filter(
                    OrganizationMemberRow.organization_id == tenant_id,
                    OrganizationMemberRow.role == "admin",
                    OrganizationMemberRow.is_active.is_(True),
                )
                .all()
            )
            return {
                **_tenant_summary(org, tstat, sub, plan, usage),
                "billing": {
                    "billing_email": billing.billing_email if billing else "",
                    "billing_name": billing.billing_name if billing else "",
                    "payment_method": billing.payment_method if billing else "manual",
                },
                "admins": [
                    {"id": u.id, "email": u.email, "full_name": u.full_name}
                    for u, _m in admins
                ],
            }

    def update_status(
        self,
        tenant_id: int,
        status: str,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, Any]:
        if status not in TENANT_SAAS_STATUSES:
            raise ValueError("Invalid status.")
        with get_session() as db:
            org = db.get(OrganizationRow, tenant_id)
            if not org:
                raise ValueError("Tenant not found.")
            tstat = db.query(TenantStatusRow).filter_by(organization_id=tenant_id).first()
            if not tstat:
                tstat = TenantStatusRow(organization_id=tenant_id, status=status)
                db.add(tstat)
            tstat.status = status
            tstat.updated_at = datetime.now()
            tstat.updated_by_platform_user_id = platform_user_id
            org.is_active = status in ("trial", "active")
            sub = db.query(SubscriptionRow).filter_by(organization_id=tenant_id).first()
            if sub:
                sub.status = status
            db.commit()
        platform_audit_log(
            f"tenant.{status}",
            platform_user_id=platform_user_id,
            resource_type="tenant",
            resource_id=str(tenant_id),
            ip_address=ip_address,
        )
        return self.get_tenant(tenant_id)

    def update_plan(
        self,
        tenant_id: int,
        plan_id: int,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, Any]:
        with get_session() as db:
            org = db.get(OrganizationRow, tenant_id)
            plan = db.get(PlanRow, plan_id)
            if not org or not plan:
                raise ValueError("Tenant or plan not found.")
            sub = db.query(SubscriptionRow).filter_by(organization_id=tenant_id).first()
            if not sub:
                sub = SubscriptionRow(organization_id=tenant_id, plan_id=plan_id, status="active")
                db.add(sub)
            else:
                sub.plan_id = plan_id
            db.commit()
        platform_audit_log(
            "plan.change",
            platform_user_id=platform_user_id,
            resource_type="tenant",
            resource_id=str(tenant_id),
            details=f"plan_id={plan_id}",
            ip_address=ip_address,
        )
        return self.get_tenant(tenant_id)

    def delete_tenant(self, tenant_id: int, *, platform_user_id: int, ip_address: str = "") -> None:
        with get_session() as db:
            org = db.get(OrganizationRow, tenant_id)
            if not org:
                raise ValueError("Tenant not found.")
            tstat = db.query(TenantStatusRow).filter_by(organization_id=tenant_id).first()
            if tstat:
                tstat.status = "cancelled"
                tstat.updated_at = datetime.now()
                tstat.updated_by_platform_user_id = platform_user_id
            org.is_active = False
            sub = db.query(SubscriptionRow).filter_by(organization_id=tenant_id).first()
            if sub:
                sub.status = "cancelled"
            db.commit()
        platform_audit_log(
            "tenant.delete",
            platform_user_id=platform_user_id,
            resource_type="tenant",
            resource_id=str(tenant_id),
            ip_address=ip_address,
        )


def _tenant_summary(org, tstat, sub, plan, usage) -> dict[str, Any]:
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "business_type": org.business_type,
        "is_active": org.is_active,
        "created_at": org.created_at.isoformat() if org.created_at else None,
        "status": tstat.status if tstat else ("active" if org.is_active else "suspended"),
        "is_locked": bool(getattr(tstat, "is_locked", False)) if tstat else False,
        "plan": {
            "id": plan.id,
            "code": plan.code,
            "name": plan.name,
        }
        if plan
        else None,
        "subscription_status": sub.status if sub else None,
        "usage": {
            "user_count": usage.user_count if usage else 0,
            "storage_bytes": usage.storage_bytes if usage else 0,
            "last_activity_at": usage.last_activity_at.isoformat()
            if usage and usage.last_activity_at
            else None,
        },
    }


class PlatformDashboardService:
    def get_dashboard(self) -> dict[str, Any]:
        with get_session() as db:
            total_tenants = db.query(OrganizationRow).count()
            status_rows = db.query(TenantStatusRow).all()
            counts = {s: 0 for s in TENANT_SAAS_STATUSES}
            for row in status_rows:
                counts[row.status] = counts.get(row.status, 0) + 1
            total_users = db.query(UserRow).filter_by(is_active=True).count()
            total_storage = sum(r.storage_bytes for r in db.query(TenantUsageRow).all())
            recent_orgs = (
                db.query(OrganizationRow).order_by(OrganizationRow.created_at.desc()).limit(5).all()
            )
            recent_logs = (
                db.query(PlatformAuditLogRow).order_by(PlatformAuditLogRow.created_at.desc()).limit(10).all()
            )
            revenue = sum(
                p.amount
                for p in db.query(PaymentRow).filter_by(status="approved").all()
            )
            return {
                "tenants": {
                    "total": total_tenants,
                    "active": counts.get("active", 0),
                    "trial": counts.get("trial", 0),
                    "suspended": counts.get("suspended", 0),
                    "expired": counts.get("expired", 0),
                    "cancelled": counts.get("cancelled", 0),
                },
                "users": {"total": total_users},
                "storage_bytes": total_storage,
                "revenue_approved": revenue,
                "recent_signups": [
                    {"id": o.id, "name": o.name, "created_at": o.created_at.isoformat() if o.created_at else None}
                    for o in recent_orgs
                ],
                "recent_activity": [
                    {
                        "action": log.action,
                        "resource_type": log.resource_type,
                        "resource_id": log.resource_id,
                        "created_at": log.created_at.isoformat() if log.created_at else None,
                    }
                    for log in recent_logs
                ],
                "system_health": {"api": "ok", "database": "ok"},
            }


class PlatformUserService:
    def list_users(
        self,
        *,
        q: str = "",
        tenant_id: int | None = None,
        admin_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        with get_session() as db:
            query = db.query(UserRow, OrganizationMemberRow, OrganizationRow).join(
                OrganizationMemberRow, OrganizationMemberRow.user_id == UserRow.id
            ).join(
                OrganizationRow, OrganizationRow.id == OrganizationMemberRow.organization_id
            )
            if tenant_id:
                query = query.filter(OrganizationMemberRow.organization_id == tenant_id)
            if admin_only:
                query = query.filter(OrganizationMemberRow.role == "admin")
            if q.strip():
                like = f"%{q.strip().lower()}%"
                query = query.filter(
                    (UserRow.email.ilike(like)) | (UserRow.full_name.ilike(like))
                )
            total = query.count()
            rows = query.order_by(UserRow.id.desc()).offset(offset).limit(limit).all()
            return {
                "total": total,
                "items": [
                    {
                        "id": u.id,
                        "email": u.email,
                        "full_name": u.full_name,
                        "is_active": u.is_active,
                        "tenant_id": org.id,
                        "tenant_name": org.name,
                        "role": m.role,
                        "membership_active": m.is_active,
                    }
                    for u, m, org in rows
                ],
            }

    def reset_password(
        self,
        user_id: int,
        new_password: str,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> None:
        _validate_password_rules(new_password)
        with get_session() as db:
            user = db.get(UserRow, user_id)
            if not user:
                raise ValueError("User not found.")
            user.password_hash = _pw_hash(new_password)
            db.commit()
        platform_audit_log(
            "user.password_reset",
            platform_user_id=platform_user_id,
            resource_type="user",
            resource_id=str(user_id),
            ip_address=ip_address,
        )

    def deactivate_user(
        self,
        user_id: int,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> None:
        with get_session() as db:
            user = db.get(UserRow, user_id)
            if not user:
                raise ValueError("User not found.")
            user.is_active = False
            db.query(OrganizationMemberRow).filter_by(user_id=user_id).update(
                {"is_active": False}
            )
            db.commit()
        platform_audit_log(
            "user.deactivate",
            platform_user_id=platform_user_id,
            resource_type="user",
            resource_id=str(user_id),
            ip_address=ip_address,
        )

    def force_logout_user(
        self,
        user_id: int,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> None:
        platform_audit_log(
            "user.force_logout",
            platform_user_id=platform_user_id,
            resource_type="user",
            resource_id=str(user_id),
            details="Tenant session invalidation requested.",
            ip_address=ip_address,
        )


class PlatformPlanService:
    def list_plans(self) -> list[dict[str, Any]]:
        with get_session() as db:
            rows = db.query(PlanRow).order_by(PlanRow.price_monthly).all()
            return [_plan_out(r) for r in rows]

    def upsert_plan(self, plan_id: int | None, data: dict[str, Any]) -> dict[str, Any]:
        with get_session() as db:
            if plan_id:
                row = db.get(PlanRow, plan_id)
                if not row:
                    raise ValueError("Plan not found.")
            else:
                row = PlanRow(code=data["code"], name=data["name"])
                db.add(row)
            for key in (
                "name",
                "code",
                "max_users",
                "max_storage_mb",
                "max_branches",
                "max_employees",
                "max_reports",
                "price_monthly",
                "is_active",
            ):
                if key in data:
                    setattr(row, key, data[key])
            if "enabled_modules" in data:
                mods = data["enabled_modules"]
                if isinstance(mods, list):
                    row.enabled_modules = modules_to_json(mods)
            db.commit()
            db.refresh(row)
            return _plan_out(row)


def _plan_out(row: PlanRow) -> dict[str, Any]:
    modules = parse_enabled_modules(getattr(row, "enabled_modules", None), plan_code=row.code)
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "max_users": row.max_users,
        "max_storage_mb": row.max_storage_mb,
        "max_branches": row.max_branches,
        "max_employees": getattr(row, "max_employees", 50),
        "max_reports": row.max_reports,
        "price_monthly": row.price_monthly,
        "is_active": row.is_active,
        "enabled_modules": modules,
    }


class PlatformBillingService:
    def list_billing(self) -> dict[str, Any]:
        with get_session() as db:
            subs = (
                db.query(SubscriptionRow, OrganizationRow, PlanRow)
                .join(OrganizationRow, OrganizationRow.id == SubscriptionRow.organization_id)
                .join(PlanRow, PlanRow.id == SubscriptionRow.plan_id)
                .all()
            )
            payments = db.query(PaymentRow).order_by(PaymentRow.created_at.desc()).limit(50).all()
            return {
                "subscriptions": [
                    {
                        "id": s.id,
                        "organization_id": org.id,
                        "organization_name": org.name,
                        "plan": plan.name,
                        "status": s.status,
                        "renewal_at": s.renewal_at.isoformat() if s.renewal_at else None,
                        "expires_at": s.expires_at.isoformat() if s.expires_at else None,
                    }
                    for s, org, plan in subs
                ],
                "payments": [_payment_out(p) for p in payments],
            }

    def create_payment(
        self,
        *,
        subscription_id: int,
        amount: float,
        currency: str = "USD",
        notes: str = "",
    ) -> dict[str, Any]:
        with get_session() as db:
            sub = db.get(SubscriptionRow, subscription_id)
            if not sub:
                raise ValueError("Subscription not found.")
            row = PaymentRow(
                subscription_id=subscription_id,
                organization_id=sub.organization_id,
                amount=amount,
                currency=currency,
                status="pending",
                notes=notes,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _payment_out(row)

    def approve_payment(
        self,
        payment_id: int,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, Any]:
        with get_session() as db:
            row = db.get(PaymentRow, payment_id)
            if not row:
                raise ValueError("Payment not found.")
            row.status = "approved"
            row.paid_at = datetime.now()
            row.approved_by_platform_user_id = platform_user_id
            sub = db.get(SubscriptionRow, row.subscription_id)
            if sub:
                sub.status = "active"
                sub.renewal_at = datetime.now() + timedelta(days=30)
            db.commit()
            db.refresh(row)
        platform_audit_log(
            "payment.approve",
            platform_user_id=platform_user_id,
            resource_type="payment",
            resource_id=str(payment_id),
            ip_address=ip_address,
        )
        return _payment_out(row)


def _payment_out(row: PaymentRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "subscription_id": row.subscription_id,
        "organization_id": row.organization_id,
        "amount": row.amount,
        "currency": row.currency,
        "status": row.status,
        "paid_at": row.paid_at.isoformat() if row.paid_at else None,
        "notes": row.notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


class PlatformSupportService:
    def overview(self) -> dict[str, Any]:
        with get_session() as db:
            failed = (
                db.query(AuditLogRow)
                .filter(AuditLogRow.action.in_(["user.login_failed", "user.mfa_failed"]))
                .order_by(AuditLogRow.created_at.desc())
                .limit(20)
                .all()
            )
            return {
                "failed_logins": [
                    {
                        "action": r.action,
                        "details": r.details,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in failed
                ],
            }

    def audit_logs(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with get_session() as db:
            rows = db.query(AuditLogRow).order_by(AuditLogRow.created_at.desc()).limit(limit).all()
            return [
                {
                    "id": r.id,
                    "organization_id": r.organization_id,
                    "user_id": r.user_id,
                    "action": r.action,
                    "details": r.details,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]


class PlatformImpersonationService:
    def start(
        self,
        tenant_id: int,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, Any]:
        with get_session() as db:
            org = db.get(OrganizationRow, tenant_id)
            if not org or not org.is_active:
                raise ValueError("Tenant not found or inactive.")
            member = (
                db.query(OrganizationMemberRow)
                .filter_by(organization_id=tenant_id, role="admin", is_active=True)
                .first()
            )
            if not member:
                member = (
                    db.query(OrganizationMemberRow)
                    .filter_by(organization_id=tenant_id, is_active=True)
                    .first()
                )
            if not member:
                raise ValueError("No active users in tenant.")
            user = db.get(UserRow, member.user_id)
            if not user:
                raise ValueError("User not found.")
            db.add(
                PlatformImpersonationSessionRow(
                    platform_user_id=platform_user_id,
                    organization_id=tenant_id,
                    read_only=True,
                    ip_address=ip_address,
                )
            )
            db.commit()
            token = create_impersonation_access_token(
                sub=user.email,
                user_id=user.id,
                org_id=tenant_id,
                role=member.role,
                platform_user_id=platform_user_id,
                read_only=True,
            )
        platform_audit_log(
            "impersonation.start",
            platform_user_id=platform_user_id,
            resource_type="tenant",
            resource_id=str(tenant_id),
            ip_address=ip_address,
        )
        return {"access_token": token, "organization_id": tenant_id, "read_only": True}

    def end(self, platform_user_id: int, *, ip_address: str = "") -> None:
        with get_session() as db:
            sessions = (
                db.query(PlatformImpersonationSessionRow)
                .filter_by(platform_user_id=platform_user_id)
                .filter(PlatformImpersonationSessionRow.ended_at.is_(None))
                .all()
            )
            for s in sessions:
                s.ended_at = datetime.now()
            db.commit()
        platform_audit_log(
            "impersonation.end",
            platform_user_id=platform_user_id,
            ip_address=ip_address,
        )


class PlatformAuditService:
    def list_logs(self, *, limit: int = 100, action: str = "") -> list[dict[str, Any]]:
        with get_session() as db:
            q = db.query(PlatformAuditLogRow).order_by(PlatformAuditLogRow.created_at.desc())
            if action.strip():
                q = q.filter(PlatformAuditLogRow.action == action.strip())
            rows = q.limit(limit).all()
            return [
                {
                    "id": r.id,
                    "platform_user_id": r.platform_user_id,
                    "action": r.action,
                    "resource_type": r.resource_type,
                    "resource_id": r.resource_id,
                    "details": r.details,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
