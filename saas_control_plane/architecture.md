# Chawa Smart SaaS Control Plane — Architecture

## Objective

Add a **separate platform layer** on top of the existing multi-tenant ERP without modifying tenant business logic, UI workflows, or backward-compatible tenant APIs.

## Layer Model

```
┌─────────────────────────────────────────────────────────────┐
│  Platform Control Plane (NEW)                              │
│  /platform/* UI  ·  /api/v1/platform/* API                   │
│  platform_users · platform_sessions · platform_audit_logs    │
└──────────────────────────┬──────────────────────────────────┘
                           │ manages lifecycle / billing only
┌──────────────────────────▼──────────────────────────────────┐
│  Tenant ERP Layer (UNCHANGED)                                │
│  /app/* UI  ·  /api/v1/* API (auth, users, hr, sales…)     │
│  users · organization_members · organizations · business data│
└─────────────────────────────────────────────────────────────┘
```

## Principles

| Rule | Implementation |
|------|----------------|
| No ERP business logic changes | Platform code in `backend/app/platform/` only |
| Tenant JWT unchanged for clients | Legacy `uid`/`oid` retained; add `type: tenant` |
| Platform users isolated | `platform_users` table — never in `organization_members` |
| Tenant isolation preserved | RLS + existing `_org_id(auth)` untouched |
| Separate auth flows | `POST /api/v1/platform/auth/login` vs `/auth/login` |
| Separate frontend tokens | `platform_access_token` vs `access_token` in localStorage |

## Component Map

| Component | Path |
|-----------|------|
| Platform ORM tables | `database/db.py` (new rows) |
| Platform migrations/seed | `database/migrations.py` |
| Platform JWT | `backend/app/platform/jwt.py` |
| Tenant JWT (extended) | `backend/app/auth/jwt.py` |
| Platform dependencies | `backend/app/platform/dependencies.py` |
| Platform services | `backend/app/platform/services.py` |
| Platform API router | `backend/app/platform/router.py` |
| Platform middleware | `backend/app/middleware/platform_guard.py` |
| Platform frontend | `frontend/src/pages/platform/*` |
| Platform API client | `frontend/src/services/platformApi.ts` |

## Request Routing

1. **Tenant API** (`/api/v1/auth`, `/api/v1/users`, …)
   - Bearer token must be tenant (`type=tenant` or legacy `type=access`)
   - Rejects `type=platform`

2. **Platform API** (`/api/v1/platform/*`)
   - Bearer token must be `type=platform`
   - Rejects tenant tokens

3. **Impersonation**
   - Platform issues short-lived tenant-scoped **read-only** token
   - Middleware blocks mutating HTTP methods when `impersonation_read_only=true`

## Data Sync

On workspace create/register, platform registry auto-creates:
- `tenant_status` row (default `trial`)
- `tenant_usage` row
- `subscriptions` row (default plan: Starter)

Platform suspend sets `tenant_status.status=suspended` **and** `organizations.is_active=false` (existing session guard).

## Roles

| Role | Capabilities |
|------|--------------|
| `platform_owner` | Full control plane + impersonation + MFA required |
| `platform_support` | Tenants, users, support tools, audit read |
| `platform_billing` | Plans, subscriptions, billing, payments |

## Deployment

No new infrastructure required. Same FastAPI app, PostgreSQL/SQLite, React frontend. Platform tables created on `init_db()` via `ensure_platform_saas_tables()`.
