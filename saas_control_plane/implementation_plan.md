# SaaS Control Plane — Implementation Plan

## Phase Order

| Phase | Scope | Key files |
|-------|-------|-----------|
| 1 | Platform identity | `database/db.py`, `platform/jwt.py`, `platform/auth.py`, `PlatformLoginPage` |
| 2 | Tenant registry | `plans`, `subscriptions`, `tenant_*` tables, tenant APIs |
| 3 | Dashboard | `GET /platform/dashboard`, `PlatformDashboardPage` |
| 4 | Tenant management UI | `PlatformTenantsPage`, detail page |
| 5 | User management | `GET /platform/users`, reset/deactivate/force-logout |
| 6 | Subscriptions | plans + subscriptions APIs and UI |
| 7 | Billing | payments table, manual approval UI |
| 8 | Support tools | audit/failed-login/activity views |
| 9 | Impersonation | read-only token + middleware |
| 10 | Platform audit | `GET /platform/audit` + logging helper |
| 11 | Security hardening | MFA for owner, route guards, tests |
| 12 | UI polish | Match MUI styling, no ERP redesign |

## Phase 1 Tasks

- [ ] Add ORM rows: `platform_users`, `platform_sessions`, `platform_audit_logs`
- [ ] Migration + seed default platform owner
- [ ] Platform JWT create/verify with `jti` session tracking
- [ ] Extend tenant JWT with `type: tenant` (backward compatible)
- [ ] Update `get_current_auth` to reject platform tokens
- [ ] Create `backend/app/platform/router.py`
- [ ] Mount at `/api/v1/platform` in `main.py`
- [ ] `POST /platform/auth/login|logout|refresh|reset-password`
- [ ] Frontend: `platformApi.ts`, `platformAuthStore.ts`, `/platform/login`

## Phase 2 Tasks

- [ ] Tables: `plans`, `subscriptions`, `tenant_status`, `tenant_usage`, `tenant_billing_profiles`
- [ ] Seed Starter / Professional / Enterprise plans
- [ ] Backfill existing organizations
- [ ] `GET/PATCH /platform/tenants` APIs

## Phases 3–4 Tasks

- [ ] Dashboard aggregation service
- [ ] Platform layout + nav
- [ ] Tenants list/detail with search/filter/actions

## Phases 5–7 Tasks

- [ ] Cross-tenant user directory
- [ ] Password reset / deactivate / force-logout
- [ ] Plans & subscriptions CRUD
- [ ] Payments + manual approval

## Phases 8–11 Tasks

- [ ] Support overview endpoints
- [ ] Impersonation session + read-only middleware
- [ ] Platform audit log viewer
- [ ] MFA enforcement for platform_owner
- [ ] Tests: `tests/test_platform_control_plane.py`

## Validation (final_validation.md)

- Platform owner login
- Tenant isolation (WF9 unchanged)
- Subscription/plan change
- Tenant suspend/activate
- Cross-tenant password reset
- User management
- Read-only impersonation
- Billing payment approval
- Platform audit entries

## Rollback Safety

Platform layer is additive. Disabling platform router leaves ERP fully functional. No existing table columns dropped or altered.
