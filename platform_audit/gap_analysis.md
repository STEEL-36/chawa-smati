# Platform Audit — Gap Analysis

**Audit date:** 2026-07-11  
**Codebase:** `zenith_v5`  
**Classification:** P0 = missing core SaaS owner functionality · P1 = missing management capability · P2 = missing convenience feature · P3 = cosmetic

---

## P0 — Missing Core SaaS Owner Functionality

These block Chawa Smart from operating as a **software-owner-managed multi-tenant SaaS**.

| Gap | Evidence | Impact |
|-----|----------|--------|
| **No platform identity layer** | Single `users` table (`database/db.py` L82–94); no `platform_users` | Cannot distinguish software owner from tenant users |
| **No platform authentication** | One login path `POST /auth/login` (`backend/app/api/v1/auth.py` L87) | Owner cannot log in independently of tenant context |
| **No platform JWT claims** | Payload: `sub`, `uid`, `oid`, `role`, `type`, `exp` only (`backend/app/auth/jwt.py` L20–27); no `user_type`, `platform_role` | Tokens cannot enforce operator vs tenant separation |
| **No platform RBAC** | Only workspace `ROLES` / `ROLE_ACCESS` (`models/models.py` L6–37); `require_workspace_roles` (`utils/security.py` L126) | No Platform Owner / Support / Billing staff roles |
| **No cross-tenant admin API** | `GET /organizations/mine` only (`backend/app/api/v1/organizations.py` L15); no list-all-tenants | Cannot view or manage all tenants |
| **No tenant lifecycle management** | `organizations.is_active` exists (`database/db.py` L60) but no suspend/activate/delete API | Cannot suspend or offboard tenants |
| **No subscription / plan system** | No DB tables; landing `PLANS` is static (`frontend/src/pages/LandingPage.tsx` L70) | Cannot sell or enforce SaaS plans |
| **No platform billing** | No billing tables or payment integration | Cannot bill tenants as SaaS customers |
| **No platform control-plane UI** | No `/platform/*` routes (`frontend/src/routes/index.tsx`) | Operators have no dashboard |

**Documented prior gap:** `migration_audit.md` L321 — *"Super Admin override: Not implemented"*

---

## P1 — Missing Management Capability

Important for day-to-day SaaS operations but secondary to core identity/billing.

| Gap | Evidence | Impact |
|-----|----------|--------|
| **No global user directory** | `UserManagementService.get_all_users` filters by current org (`services/services.py` L810–827) | Support cannot search users across tenants |
| **No cross-tenant password reset** | `reset_password` requires org membership (`services/services.py` L884–908) | Owner cannot reset tenant admin passwords remotely |
| **No impersonation (production-safe)** | Dev-only `_impersonate_org_admin` in `scripts/capture_landing_screenshots.py` L132; blocked in prod | Support cannot assist tenants safely |
| **No force-logout / session revocation** | `POST /auth/logout` is self-only (`backend/app/api/v1/auth.py` L147) | Cannot terminate compromised sessions platform-wide |
| **No plan change / entitlement API** | Storage quota only via `organizations.settings_json` (`utils/upload_quota.py`) | Cannot upgrade/downgrade tenant features |
| **No dedicated audit log viewer** | `audit_logs` table exists (`database/db.py` L816) but no list API | Tenant admins and operators cannot browse audit trail in UI |
| **No platform support staff role** | Not in `ROLES` | Cannot delegate limited operator access |
| **No platform billing staff role** | Not in `ROLES` | Finance team cannot manage SaaS revenue separately |
| **No tenant usage dashboard (platform view)** | Per-tenant storage in `settings_json` only; no aggregator API | Owner cannot see fleet-wide usage |
| **No tenant data access policy** | Strong isolation (`tests/test_security_tenant.py`) — by design no bypass | Support requires impersonation or DB access |

---

## P2 — Missing Convenience Features

| Gap | Evidence | Impact |
|-----|----------|--------|
| **No platform dashboard / metrics** | No routes or APIs | Manual ops / DB queries required |
| **No tenant onboarding pipeline (operator)** | Self-service `POST /auth/workspace` only | Owner cannot provision tenants |
| **No bulk tenant operations** | N/A | Slow fleet management |
| **No webhook / notification for tenant events** | N/A | No proactive ops alerts |
| **No feature flags per plan** | Module access is role-based only | Cannot gate features by subscription tier |
| **Manager decision log only** | `manager.py` returns `decision_log: []` placeholder pattern | Partial operational history, not full audit UX |
| **No org delete / GDPR export (platform)** | N/A | Compliance friction |

---

## P3 — Cosmetic / Messaging Gaps

| Gap | Evidence | Impact |
|-----|----------|--------|
| **Marketing claims "cloud platform" / pricing** | `LandingPage.tsx` — enterprise SaaS copy | User expectation mismatch vs actual control plane |
| **"Finance & Billing" report category** | `ReportsPage.tsx`, `business_reports.py` | Refers to **tenant ERP** finance, not SaaS billing |
| **`backend/app/models/platform.py` naming** | Re-exports audit/jobs/reports (`platform.py` L1–5) | Misleading — suggests SaaS platform models |
| **`migration/database.md` "Platform" section** | Operational tables, not SaaS (`migration/database.md` L92) | Documentation ambiguity |

---

## What Exists Today (Strengths — Not Gaps)

These are **implemented well** and should be preserved when adding a platform layer:

| Capability | Evidence |
|------------|----------|
| Multi-tenant workspace model | `organizations` + `organization_members` |
| Tenant data isolation | RLS (`database/migrations.py`), `_org_id(auth)`, WF9 PASS (`scripts/run_business_workflow_validation.py`) |
| Workspace admin user management | `backend/app/api/v1/users.py`, `UsersPage.tsx`, `SettingsPage.tsx` |
| Workspace RBAC (9 roles) | `models/models.py` `ROLE_ACCESS` |
| Per-tenant storage quota tracking | `utils/upload_quota.py` |
| Immutable audit log writes | `audit_logs` + DB triggers |
| MFA, rate limiting, password reset | `auth.py`, `utils/security.py` |

---

## Recommended Build Order (For Future Implementation — Audit Only)

1. **P0:** Platform user model + auth + JWT separation + platform RBAC middleware  
2. **P0:** Platform API router (`/platform/tenants`, `/platform/users`, lifecycle)  
3. **P0:** Subscriptions/plans schema + entitlement checks  
4. **P1:** Platform dashboard UI + audit viewer + impersonation with audit trail  
5. **P1:** Billing integration (Stripe/etc.) + platform billing staff role  
6. **P2:** Fleet metrics, bulk ops, feature flags  

*This section is advisory only — no implementation was performed in this audit.*
