# Platform Owner / SaaS Control Panel — Final Audit Report

**Product:** Chawa Smart ERP (`zenith_v5`)  
**Audit date:** 2026-07-11  
**Scope:** Full codebase — auth, database, APIs, frontend, security  
**Deliverables:** `database_structure.md`, `frontend_pages.md`, `gap_analysis.md`, this report

---

## Bottom Line

**A true SaaS platform-owner layer does not exist.**

The system is a **multi-tenant workspace ERP** with strong per-organization isolation. It supports **tenant admins** and **tenant users** well inside each workspace. It does **not** support a separate **platform owner**, **platform support staff**, or **platform billing staff** control plane.

---

## Role Model — What Exists vs What Is Missing

| Role | Exists? | How implemented |
|------|---------|-----------------|
| **Platform Owner** | **No** | No table, login, JWT claim, API, or UI |
| **Platform Support Staff** | **No** | Not in `ROLES` or any RBAC |
| **Platform Billing Staff** | **No** | Not in `ROLES`; no SaaS billing schema |
| **Tenant Admin** | **Yes** | Workspace `admin` role via `organization_members.role` |
| **Tenant User** | **Yes** | Other workspace roles: `manager`, `sales`, `hr`, etc. |

**Workspace roles** (`models/models.py` L6–9):
`admin`, `manager`, `accountant`, `sales`, `inventory`, `hr`, `restaurant_cashier`, `restaurant_waiter`, `restaurant_kitchen`

---

## Section 1 — Authentication

### Is there a separate platform user table?
**No.** Single global table: `users` (`database/db.py` L82–94).

### Are platform users stored separately from tenant users?
**No.** All humans are `users`; tenancy is via `organization_members`.

### Can a platform owner log in independently of tenants?
**No.** Single endpoint `POST /auth/login` (`backend/app/api/v1/auth.py` L87–101). Login hydrates first active workspace membership (`services/services.py` login flow). No operator-only login.

### Are JWT tokens differentiated (platform vs tenant)?
**No.** One token shape for everyone.

**Access token claims** (`backend/app/auth/jwt.py` L20–27):

| Claim | Present | Meaning |
|-------|---------|---------|
| `sub` | Yes | User email |
| `uid` | Yes | User ID |
| `oid` | Yes | Current organization ID (tenant) |
| `role` | Yes | **Workspace** role from membership |
| `type` | Yes | `"access"` or `"refresh"` (not user type) |
| `exp` | Yes | Expiry |
| `user_type` | **No** | — |
| `platform_role` | **No** | — |
| `organization_id` | **No** (uses `oid`) | — |

**Session hydration** (`backend/app/auth/session.py` L13–40): validates `organization_members` + `organizations.is_active`; sets tenant context via `set_tenant_org_id`.

---

## Section 2 — Database

See **`platform_audit/database_structure.md`** for full table inventory.

**Summary:**
- **Tenant** = `organizations` (no `tenants` / `workspaces` tables)
- **Membership** = `organization_members`
- **Users** = single `users` table
- **Subscriptions / plans / SaaS billing** = **missing**
- **"Platform" tables** = audit logs, jobs, uploads, reports (infrastructure, not SaaS control plane)

---

## Section 3 — Platform Owner Capabilities

| Capability | Yes / No | Files responsible |
|------------|----------|-------------------|
| View all tenants | **No** | Only `GET /organizations/mine` — `backend/app/api/v1/organizations.py` |
| View all users | **No** | `GET /users` scoped to current org — `backend/app/api/v1/users.py`, `services/services.py` L810 |
| Suspend tenants | **No** | `is_active` on `OrganizationRow` unused by API — `database/db.py` L60 |
| Activate tenants | **No** | Same |
| Delete tenants | **No** | No API |
| Reset tenant admin passwords | **No** (platform) | Workspace admin can reset within org — `users.py` L119, `services/services.py` L884 |
| Force logout users | **No** | Self logout only — `auth.py` L147 |
| View tenant usage | **Partial** | Storage quota/usage in `settings_json` — `utils/upload_quota.py`; no fleet view |
| View subscriptions | **No** | No schema |
| Change plans | **No** | Static landing plans only — `LandingPage.tsx` L70 |
| Access tenant data (cross-tenant) | **No** | Isolation enforced — `test_security_tenant.py`, RLS |
| Impersonate tenant admin | **No** (prod) | Dev script only — `scripts/capture_landing_screenshots.py` L132 |

---

## Section 4 — Tenant Admin Capabilities

Workspace `admin` role — **Yes**, within current organization only.

| Capability | Yes / No | APIs | UI |
|------------|----------|------|-----|
| Create users | **Yes** | `POST /users` | `/app/users`, `/app/settings` (users tab) |
| Edit users | **Partial** | Role, discount settings | `PATCH /users/{id}/role`, `PATCH /users/{id}/discount-settings` |
| Disable users | **Yes** | `POST /users/{id}/toggle-active` | `UsersPage.tsx`, `SettingsPage.tsx` |
| Reset passwords | **Yes** | `POST /users/{id}/reset-password` | `UsersPage.tsx` |
| Assign roles | **Yes** | `PATCH /users/{id}/role` | `UsersPage.tsx` (admin-only for `admin` role — `services/services.py` L764) |
| View audit logs | **No** (dedicated UI) | Writes to `audit_logs` only | Manager decision log partial — `ManagerPage.tsx` |
| Manage departments | **Yes** | `GET/POST /hr/departments`, `DELETE /hr/departments/{id}` | `/app/hr` — `HrPage.tsx` |

**RBAC enforcement:**
- API: `require_workspace_roles(auth, "admin", "manager")` — `utils/security.py` L126
- API module gate: `require_module("users")` — `backend/app/deps.py` L102
- UI: `ProtectedRoute.tsx` + `canAccess(module)`

**Additional tenant admin features** (`/app/settings` — `SettingsPage.tsx`):
- Branding, company logo, business profile
- Claim routing rules
- Expense limits

---

## Section 5 — Frontend

See **`platform_audit/frontend_pages.md`**.

**No platform-owner UI exists.** All management is under `/app/*` for the active workspace.

---

## Section 6 — Security

| Check | Result | Evidence |
|-------|--------|----------|
| Platform owner cannot accidentally belong to a tenant | **N/A** | No platform-owner concept; all users can be org members |
| Tenant admin cannot access platform routes | **N/A** | No platform routes exist |
| Tenant isolation intact | **Yes** | RLS, `organization_id`, `require_org_member`, tests |
| JWT claims enforce platform/tenant separation | **No** | Single token type; `oid` always tenant context |
| RBAC supports platform-level roles | **No** | Workspace `ROLE_ACCESS` only |

**Tenant isolation evidence:**
- `database/tenant_context.py` — per-request org context
- `database/migrations.py` — PostgreSQL RLS policies
- `tests/test_security_tenant.py` — cross-org delete blocked
- `tests/test_security_rbac.py` — sales cannot manage users
- `scripts/run_business_workflow_validation.py` — WF9 tenant isolation PASS

---

## Section 7 — Gap Analysis

See **`platform_audit/gap_analysis.md`**.

| Priority | Count (themes) |
|----------|----------------|
| P0 | Platform identity, auth, RBAC, tenant fleet API, subscriptions, billing, control-plane UI |
| P1 | Global directory, impersonation, force-logout, audit viewer, plan changes |
| P2 | Platform dashboard, bulk ops, feature flags |
| P3 | Marketing vs reality, naming ambiguity |

---

## Final Questions — Direct Answers

### 1. Does a true SaaS platform-owner layer exist?
**No.** The architecture is multi-tenant **workspace ERP**, not a SaaS operator control plane. Evidence: single `users` table, single login, JWT with `oid`+workspace `role`, no platform APIs or UI, `migration_audit.md` L321 documents super-admin as not implemented.

### 2. Can I manage all tenants as the software owner?
**No.** You can only see organizations you belong to via `GET /organizations/mine`. There is no list-all, suspend, or provision API.

### 3. Can I manage subscriptions/plans?
**No.** Plans appear on the marketing landing page only. No database tables, APIs, or admin UI for subscriptions.

### 4. Can I suspend or activate tenants?
**No.** `organizations.is_active` exists but no endpoint toggles it. Inactive orgs are rejected at session hydration (`session.py` L33–34) if set manually in DB.

### 5. Can I reset tenant admin passwords?
**Not as platform owner.** A workspace `admin` can reset passwords for users in **their** org (`POST /users/{id}/reset-password`). Cross-tenant reset does not exist.

### 6. Can I view all organizations?
**No.** Only `GET /organizations/mine` for the authenticated user's memberships.

### 7. What is missing before Chawa Smart can operate as a multi-tenant SaaS platform?

**Minimum required (P0):**

1. **Platform identity** — separate operator accounts or `user_type` with `platform_role`
2. **Platform authentication** — operator login independent of tenant `oid`
3. **JWT / middleware separation** — platform tokens vs tenant tokens; route guards
4. **Platform RBAC** — owner, support, billing staff roles
5. **Fleet APIs** — list/create/suspend/activate/delete tenants; global user search
6. **Subscriptions & plans** — schema, entitlements, enforcement
7. **SaaS billing** — payment provider, invoices, dunning
8. **Platform control-panel UI** — `/platform/*` dashboard
9. **Operator audit trail** — cross-tenant actions logged and viewable
10. **Safe support tools** — impersonation with consent/audit (replacing dev-only script)

**Already in place (build on this):**
- Strong tenant isolation (RLS + app-layer scoping)
- Mature workspace admin and RBAC
- Self-service registration and workspace creation
- Per-tenant storage quotas (foundation for plan limits)

---

## Key Evidence Files (Quick Reference)

```
database/db.py                         — UserRow, OrganizationRow, OrganizationMemberRow, AuditLogRow
backend/app/auth/jwt.py                — JWT payload (no platform claims)
backend/app/auth/session.py            — Membership hydration
backend/app/auth/dependencies.py       — get_current_auth, require_module
backend/app/api/v1/auth.py             — login, register, /me, switch-organization
backend/app/api/v1/organizations.py    — GET /organizations/mine only
backend/app/api/v1/users.py            — workspace user management
backend/app/api/v1/router.py           — no platform router
backend/app/models/platform.py         — audit/jobs (not SaaS platform)
models/models.py                       — ROLES, ROLE_ACCESS (workspace only)
services/services.py                   — AuthService, UserManagementService
utils/security.py                      — require_workspace_roles (no platform roles)
utils/upload_quota.py                  — per-tenant storage only
frontend/src/routes/index.tsx          — no /platform routes
frontend/src/pages/SettingsPage.tsx    — workspace Admin Portal
frontend/src/pages/UsersPage.tsx       — Staff Accounts
frontend/src/pages/LandingPage.tsx     — static PLANS marketing
migration_audit.md L321                  — super-admin not implemented
scripts/capture_landing_screenshots.py   — dev-only impersonation
tests/test_security_tenant.py          — tenant isolation tests
```

---

*Audit complete. No implementation was performed.*
