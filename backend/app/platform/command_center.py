"""Platform Owner Command Center — extended services (SaaS layer only)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, text

from backend.app.platform.audit import platform_audit_log
from backend.app.platform.modules import (
    DEFAULT_MODULES_BY_PLAN,
    ERP_MODULES,
    MODULE_LABELS,
    module_matrix,
    modules_to_json,
    parse_enabled_modules,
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
    engine,
    get_session,
)
from services.services import _pw_hash, _validate_email, _validate_password_rules
from utils.upload_quota import get_usage_bytes


def _db_ping() -> dict[str, Any]:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "latency_ms": 1}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


def _disk_usage() -> dict[str, Any]:
    try:
        usage = shutil.disk_usage(os.getcwd())
        pct = round((usage.used / usage.total) * 100, 1) if usage.total else 0
        return {
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "percent_used": pct,
        }
    except Exception:
        return {"total_bytes": 0, "used_bytes": 0, "free_bytes": 0, "percent_used": 0}


class PlatformCommandDashboardService:
    """Real-time owner dashboard KPIs."""

    def get_dashboard(self) -> dict[str, Any]:
        with get_session() as db:
            total_tenants = db.query(OrganizationRow).count()
            status_rows = db.query(TenantStatusRow).all()
            counts = {s: 0 for s in TENANT_SAAS_STATUSES}
            locked_count = 0
            for row in status_rows:
                counts[row.status] = counts.get(row.status, 0) + 1
                if getattr(row, "is_locked", False):
                    locked_count += 1

            total_users = db.query(UserRow).filter_by(is_active=True).count()
            today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            active_today = (
                db.query(func.count(func.distinct(AuditLogRow.user_id)))
                .filter(AuditLogRow.action == "user.login")
                .filter(AuditLogRow.created_at >= today_start)
                .filter(AuditLogRow.user_id.isnot(None))
                .scalar()
                or 0
            )
            total_storage = sum(r.storage_bytes for r in db.query(TenantUsageRow).all())

            approved = db.query(PaymentRow).filter_by(status="approved").all()
            revenue_total = sum(p.amount for p in approved)
            month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            revenue_month = sum(p.amount for p in approved if p.paid_at and p.paid_at >= month_start)
            revenue_annual = revenue_month * 12

            pending_renewals = (
                db.query(SubscriptionRow)
                .filter(SubscriptionRow.renewal_at.isnot(None))
                .filter(SubscriptionRow.renewal_at <= datetime.now() + timedelta(days=14))
                .count()
            )

            failed_logins = (
                db.query(AuditLogRow)
                .filter(AuditLogRow.action.in_(["user.login_failed", "user.mfa_failed"]))
                .filter(AuditLogRow.created_at >= datetime.now() - timedelta(days=7))
                .count()
            )

            recent_orgs = (
                db.query(OrganizationRow).order_by(OrganizationRow.created_at.desc()).limit(5).all()
            )
            recent_logs = (
                db.query(PlatformAuditLogRow)
                .order_by(PlatformAuditLogRow.created_at.desc())
                .limit(10)
                .all()
            )

            disk = _disk_usage()
            db_health = _db_ping()

            return {
                "tenants": {
                    "total": total_tenants,
                    "active": counts.get("active", 0),
                    "trial": counts.get("trial", 0),
                    "suspended": counts.get("suspended", 0),
                    "expired": counts.get("expired", 0),
                    "cancelled": counts.get("cancelled", 0),
                    "locked": locked_count,
                },
                "users": {"total": total_users, "active_today": active_today},
                "storage_bytes": total_storage,
                "revenue": {
                    "total_approved": revenue_total,
                    "monthly": revenue_month,
                    "annual_estimated": revenue_annual,
                },
                "pending_renewals": pending_renewals,
                "failed_logins_7d": failed_logins,
                "recent_signups": [
                    {
                        "id": o.id,
                        "name": o.name,
                        "created_at": o.created_at.isoformat() if o.created_at else None,
                    }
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
                "system_health": {
                    "api": "ok",
                    "database": db_health.get("status", "unknown"),
                    "frontend": "ok",
                    "storage_percent": disk.get("percent_used", 0),
                },
            }


class PlatformTenantCommandService:
    """Extended tenant management for command center."""

    def create_tenant(
        self,
        *,
        business_name: str,
        admin_email: str,
        admin_password: str,
        admin_name: str,
        plan_code: str = "starter",
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, Any]:
        business_name = business_name.strip()
        admin_name = admin_name.strip()
        admin_email = _validate_email(admin_email)
        _validate_password_rules(admin_password)
        if not business_name or not admin_name:
            raise ValueError("Business name and admin name required.")

        slug_base = "".join(c if c.isalnum() else "-" for c in business_name.lower()).strip("-")[:40]
        slug = f"{slug_base}-{uuid.uuid4().hex[:6]}"

        with get_session() as db:
            plan = db.query(PlanRow).filter_by(code=plan_code).first()
            if not plan:
                raise ValueError("Plan not found.")
            if db.query(UserRow).filter_by(email=admin_email).first():
                raise ValueError("Email already registered.")

            org = OrganizationRow(
                name=business_name,
                slug=slug,
                business_type="Other",
                is_active=True,
            )
            db.add(org)
            db.flush()

            user = UserRow(
                full_name=admin_name,
                email=admin_email,
                password_hash=_pw_hash(admin_password),
                role="admin",
            )
            db.add(user)
            db.flush()
            db.add(
                OrganizationMemberRow(
                    organization_id=org.id,
                    user_id=user.id,
                    role="admin",
                    is_active=True,
                )
            )
            db.add(TenantStatusRow(organization_id=org.id, status="trial", is_locked=False))
            db.add(
                SubscriptionRow(
                    organization_id=org.id,
                    plan_id=plan.id,
                    status="trial",
                    renewal_at=datetime.now() + timedelta(days=30),
                )
            )
            db.add(
                TenantBillingProfileRow(
                    organization_id=org.id,
                    billing_name=business_name,
                    billing_email=admin_email,
                    payment_method="manual",
                )
            )
            db.add(
                TenantUsageRow(
                    organization_id=org.id,
                    user_count=1,
                    storage_bytes=0,
                    last_activity_at=datetime.now(),
                )
            )
            db.commit()
            tenant_id = org.id

        platform_audit_log(
            "tenant.create",
            platform_user_id=platform_user_id,
            resource_type="tenant",
            resource_id=str(tenant_id),
            details=admin_email,
            ip_address=ip_address,
        )
        from backend.app.platform.services import PlatformTenantService

        return PlatformTenantService().get_tenant(tenant_id)

    def set_locked(
        self,
        tenant_id: int,
        locked: bool,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, Any]:
        with get_session() as db:
            org = db.get(OrganizationRow, tenant_id)
            if not org:
                raise ValueError("Tenant not found.")
            tstat = db.query(TenantStatusRow).filter_by(organization_id=tenant_id).first()
            if not tstat:
                tstat = TenantStatusRow(organization_id=tenant_id, status="active")
                db.add(tstat)
            tstat.is_locked = locked
            tstat.updated_at = datetime.now()
            tstat.updated_by_platform_user_id = platform_user_id
            db.commit()

        platform_audit_log(
            "tenant.lock" if locked else "tenant.unlock",
            platform_user_id=platform_user_id,
            resource_type="tenant",
            resource_id=str(tenant_id),
            ip_address=ip_address,
        )
        from backend.app.platform.services import PlatformTenantService

        return PlatformTenantService().get_tenant(tenant_id)

    def reset_admin_password(
        self,
        tenant_id: int,
        new_password: str,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, str]:
        _validate_password_rules(new_password)
        with get_session() as db:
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
                raise ValueError("No active admin for tenant.")
            user = db.get(UserRow, member.user_id)
            if not user:
                raise ValueError("Admin user not found.")
            user.password_hash = _pw_hash(new_password)
            db.commit()
            email = user.email

        platform_audit_log(
            "tenant.admin_password_reset",
            platform_user_id=platform_user_id,
            resource_type="tenant",
            resource_id=str(tenant_id),
            details=email,
            ip_address=ip_address,
        )
        return {"message": "Admin password reset", "email": email}

    def tenant_audit_trail(self, tenant_id: int, *, limit: int = 100) -> list[dict[str, Any]]:
        with get_session() as db:
            platform_logs = (
                db.query(PlatformAuditLogRow)
                .filter(
                    PlatformAuditLogRow.resource_type == "tenant",
                    PlatformAuditLogRow.resource_id == str(tenant_id),
                )
                .order_by(PlatformAuditLogRow.created_at.desc())
                .limit(limit)
                .all()
            )
            tenant_logs = (
                db.query(AuditLogRow)
                .filter_by(organization_id=tenant_id)
                .order_by(AuditLogRow.created_at.desc())
                .limit(limit)
                .all()
            )
            items = [
                {
                    "source": "platform",
                    "action": r.action,
                    "details": r.details,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in platform_logs
            ] + [
                {
                    "source": "tenant",
                    "action": r.action,
                    "details": r.details,
                    "user_id": r.user_id,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in tenant_logs
            ]
            items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
            return items[:limit]


class PlatformUserCommandService:
    def enable_user(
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
            user.is_active = True
            db.query(OrganizationMemberRow).filter_by(user_id=user_id).update({"is_active": True})
            db.commit()
        platform_audit_log(
            "user.enable",
            platform_user_id=platform_user_id,
            resource_type="user",
            resource_id=str(user_id),
            ip_address=ip_address,
        )

    def login_history(self, user_id: int, *, limit: int = 50) -> list[dict[str, Any]]:
        with get_session() as db:
            rows = (
                db.query(AuditLogRow)
                .filter_by(user_id=user_id)
                .filter(
                    AuditLogRow.action.in_(
                        ["user.login", "user.login_failed", "user.logout", "user.mfa_failed"]
                    )
                )
                .order_by(AuditLogRow.created_at.desc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "action": r.action,
                    "details": r.details,
                    "ip_address": r.ip_address,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]


class PlatformPlanCommandService:
    def delete_plan(self, plan_id: int, *, platform_user_id: int, ip_address: str = "") -> None:
        with get_session() as db:
            plan = db.get(PlanRow, plan_id)
            if not plan:
                raise ValueError("Plan not found.")
            in_use = db.query(SubscriptionRow).filter_by(plan_id=plan_id).count()
            if in_use:
                raise ValueError("Plan is assigned to tenants — deactivate instead.")
            db.delete(plan)
            db.commit()
        platform_audit_log(
            "plan.delete",
            platform_user_id=platform_user_id,
            resource_type="plan",
            resource_id=str(plan_id),
            ip_address=ip_address,
        )

    def module_catalog(self) -> dict[str, Any]:
        return {"modules": ERP_MODULES, "labels": MODULE_LABELS, "defaults": DEFAULT_MODULES_BY_PLAN}


class PlatformBillingCommandService:
    def extend_subscription(
        self,
        subscription_id: int,
        days: int,
        *,
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, Any]:
        with get_session() as db:
            sub = db.get(SubscriptionRow, subscription_id)
            if not sub:
                raise ValueError("Subscription not found.")
            base = sub.renewal_at or datetime.now()
            sub.renewal_at = base + timedelta(days=max(1, days))
            sub.status = "active"
            db.commit()
        platform_audit_log(
            "subscription.extend",
            platform_user_id=platform_user_id,
            resource_type="subscription",
            resource_id=str(subscription_id),
            details=f"days={days}",
            ip_address=ip_address,
        )
        return {"subscription_id": subscription_id, "renewal_at": sub.renewal_at.isoformat()}

    def issue_credit(
        self,
        *,
        subscription_id: int,
        amount: float,
        notes: str,
        platform_user_id: int,
        ip_address: str = "",
    ) -> dict[str, Any]:
        with get_session() as db:
            sub = db.get(SubscriptionRow, subscription_id)
            if not sub:
                raise ValueError("Subscription not found.")
            row = PaymentRow(
                subscription_id=subscription_id,
                organization_id=sub.organization_id,
                amount=-abs(amount),
                currency="USD",
                status="approved",
                notes=notes or "Platform credit",
                paid_at=datetime.now(),
                approved_by_platform_user_id=platform_user_id,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        platform_audit_log(
            "billing.credit",
            platform_user_id=platform_user_id,
            resource_type="payment",
            resource_id=str(row.id),
            ip_address=ip_address,
        )
        return {
            "id": row.id,
            "amount": row.amount,
            "status": row.status,
            "notes": row.notes,
        }

    def revenue_summary(self) -> dict[str, Any]:
        with get_session() as db:
            payments = db.query(PaymentRow).all()
            approved = [p for p in payments if p.status == "approved"]
            pending = [p for p in payments if p.status == "pending"]
            outstanding = sum(p.amount for p in pending)
            return {
                "revenue_approved": sum(p.amount for p in approved),
                "outstanding": outstanding,
                "expiring_subscriptions": db.query(SubscriptionRow)
                .filter(SubscriptionRow.renewal_at <= datetime.now() + timedelta(days=30))
                .count(),
                "payment_count": len(payments),
            }


class PlatformSecurityService:
    def overview(self) -> dict[str, Any]:
        with get_session() as db:
            failed = (
                db.query(AuditLogRow)
                .filter(AuditLogRow.action.in_(["user.login_failed", "user.mfa_failed"]))
                .order_by(AuditLogRow.created_at.desc())
                .limit(50)
                .all()
            )
            inactive_users = db.query(UserRow).filter_by(is_active=False).count()
            active_platform_sessions = (
                db.query(PlatformSessionRow)
                .filter(PlatformSessionRow.revoked_at.is_(None))
                .filter(PlatformSessionRow.expires_at > datetime.now())
                .count()
            )
            expired_sessions = (
                db.query(PlatformSessionRow)
                .filter(PlatformSessionRow.expires_at <= datetime.now())
                .count()
            )
            mfa_enabled = db.query(PlatformUserRow).filter_by(mfa_enabled=True).count()
            return {
                "failed_logins": [
                    {
                        "action": r.action,
                        "details": r.details,
                        "organization_id": r.organization_id,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in failed
                ],
                "blocked_accounts": inactive_users,
                "active_sessions": active_platform_sessions,
                "expired_sessions": expired_sessions,
                "mfa_enabled_operators": mfa_enabled,
            }

    def revoke_platform_sessions(self, platform_user_id: int, *, actor_id: int, ip_address: str = "") -> int:
        with get_session() as db:
            rows = (
                db.query(PlatformSessionRow)
                .filter_by(platform_user_id=platform_user_id)
                .filter(PlatformSessionRow.revoked_at.is_(None))
                .all()
            )
            for row in rows:
                row.revoked_at = datetime.now()
            db.commit()
            count = len(rows)
        platform_audit_log(
            "security.revoke_sessions",
            platform_user_id=actor_id,
            resource_type="platform_user",
            resource_id=str(platform_user_id),
            ip_address=ip_address,
        )
        return count


class PlatformAnalyticsService:
    def get_analytics(self) -> dict[str, Any]:
        with get_session() as db:
            orgs = db.query(OrganizationRow).order_by(OrganizationRow.created_at).all()
            now = datetime.now()
            months: list[dict[str, Any]] = []
            for i in range(5, -1, -1):
                start = (now.replace(day=1) - timedelta(days=30 * i)).replace(day=1)
                end = (start + timedelta(days=32)).replace(day=1)
                new_tenants = sum(1 for o in orgs if o.created_at and start <= o.created_at < end)
                months.append({"month": start.strftime("%Y-%m"), "new_tenants": new_tenants})

            total_tenants = len(orgs)
            active = db.query(TenantStatusRow).filter_by(status="active").count()
            cancelled = db.query(TenantStatusRow).filter_by(status="cancelled").count()
            churn = round((cancelled / total_tenants) * 100, 1) if total_tenants else 0
            retention = round(100 - churn, 1)

            payments = db.query(PaymentRow).filter_by(status="approved").all()
            revenue_by_month: dict[str, float] = {}
            for p in payments:
                if not p.paid_at:
                    continue
                key = p.paid_at.strftime("%Y-%m")
                revenue_by_month[key] = revenue_by_month.get(key, 0) + p.amount
            revenue_trend = [
                {"month": m["month"], "revenue": revenue_by_month.get(m["month"], 0)}
                for m in months
            ]

            module_usage = {m: 0 for m in ERP_MODULES}
            for org in orgs:
                try:
                    settings = json.loads(org.settings_json or "{}")
                    mods = settings.get("enabled_modules") or []
                    for mod in mods:
                        if mod in module_usage:
                            module_usage[mod] += 1
                except json.JSONDecodeError:
                    pass

            return {
                "growth_rate": months[-1]["new_tenants"] if months else 0,
                "tenant_trend": months,
                "revenue_trend": revenue_trend,
                "user_trend": months,
                "most_used_modules": sorted(
                    [{"module": k, "count": v} for k, v in module_usage.items()],
                    key=lambda x: x["count"],
                    reverse=True,
                ),
                "churn_rate": churn,
                "retention_rate": retention,
            }


class PlatformBackupService:
    def status(self) -> dict[str, Any]:
        backup_dir = os.getenv("BACKUP_DIR", "backups")
        os.makedirs(backup_dir, exist_ok=True)
        files = []
        for name in os.listdir(backup_dir):
            path = os.path.join(backup_dir, name)
            if os.path.isfile(path):
                files.append(
                    {
                        "name": name,
                        "size_bytes": os.path.getsize(path),
                        "modified_at": datetime.fromtimestamp(os.path.getmtime(path)).isoformat(),
                    }
                )
        files.sort(key=lambda x: x["modified_at"], reverse=True)
        latest = files[0] if files else None
        return {
            "last_backup": latest,
            "backup_count": len(files),
            "backup_dir": backup_dir,
            "status": "ok" if latest else "none",
        }

    def create_backup(self, *, platform_user_id: int, ip_address: str = "") -> dict[str, Any]:
        backup_dir = os.getenv("BACKUP_DIR", "backups")
        os.makedirs(backup_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        meta_path = os.path.join(backup_dir, f"backup_meta_{stamp}.json")
        db_url = os.getenv("DATABASE_URL", "")
        meta = {
            "created_at": datetime.now().isoformat(),
            "database_url": "postgresql" if db_url.startswith("postgresql") else "sqlite",
            "created_by_platform_user_id": platform_user_id,
            "status": "metadata_only",
        }
        if db_url.startswith("postgresql"):
            try:
                subprocess.run(
                    [
                        "pg_dump",
                        db_url,
                        "-Fc",
                        "-f",
                        os.path.join(backup_dir, f"backup_{stamp}.dump"),
                    ],
                    check=True,
                    timeout=300,
                    capture_output=True,
                )
                meta["status"] = "completed"
                meta["dump_file"] = f"backup_{stamp}.dump"
            except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
                meta["status"] = "metadata_only"
                meta["error"] = str(exc)
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
        platform_audit_log(
            "backup.create",
            platform_user_id=platform_user_id,
            resource_type="backup",
            resource_id=stamp,
            ip_address=ip_address,
        )
        return meta

    def list_metadata(self) -> list[dict[str, Any]]:
        backup_dir = os.getenv("BACKUP_DIR", "backups")
        if not os.path.isdir(backup_dir):
            return []
        out = []
        for name in os.listdir(backup_dir):
            if not name.endswith(".json"):
                continue
            path = os.path.join(backup_dir, name)
            try:
                with open(path, encoding="utf-8") as fh:
                    out.append(json.load(fh))
            except (json.JSONDecodeError, OSError):
                continue
        out.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return out


class PlatformSystemService:
    def monitor(self) -> dict[str, Any]:
        disk = _disk_usage()
        db_health = _db_ping()
        alerts: list[str] = []
        if disk.get("percent_used", 0) > 85:
            alerts.append("Disk usage above 85%")
        if db_health.get("status") != "ok":
            alerts.append("Database health check failed")

        with get_session() as db:
            pending_jobs = db.execute(
                text("SELECT COUNT(*) FROM background_jobs WHERE status = 'pending'")
            ).scalar()
            try:
                pending_jobs = int(pending_jobs or 0)
            except (TypeError, ValueError):
                pending_jobs = 0

        return {
            "cpu_percent": 0,
            "ram_percent": 0,
            "disk": disk,
            "database": db_health,
            "api": {"status": "ok"},
            "frontend": {"status": "ok"},
            "background_jobs": {"pending": pending_jobs},
            "alerts": alerts,
            "checked_at": datetime.now().isoformat(),
        }


class PlatformImpersonationCommandService:
    def list_sessions(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with get_session() as db:
            rows = (
                db.query(PlatformImpersonationSessionRow, PlatformUserRow, OrganizationRow)
                .join(PlatformUserRow, PlatformUserRow.id == PlatformImpersonationSessionRow.platform_user_id)
                .join(OrganizationRow, OrganizationRow.id == PlatformImpersonationSessionRow.organization_id)
                .order_by(PlatformImpersonationSessionRow.started_at.desc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "id": s.id,
                    "platform_user": pu.email,
                    "tenant": org.name,
                    "tenant_id": org.id,
                    "read_only": s.read_only,
                    "started_at": s.started_at.isoformat() if s.started_at else None,
                    "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                    "ip_address": s.ip_address,
                }
                for s, pu, org in rows
            ]


def enrich_plan_output(row: PlanRow) -> dict[str, Any]:
    modules = parse_enabled_modules(row.enabled_modules, plan_code=row.code)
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
        "module_matrix": module_matrix(modules),
    }


def enrich_tenant_summary(org, tstat, sub, plan, usage) -> dict[str, Any]:
    from backend.app.platform.services import _tenant_summary

    out = _tenant_summary(org, tstat, sub, plan, usage)
    out["is_locked"] = bool(getattr(tstat, "is_locked", False)) if tstat else False
    if plan:
        out["plan"] = enrich_plan_output(plan)
    return out
