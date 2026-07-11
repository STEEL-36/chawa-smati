# Chawa Smati (BizTrack) — Flet → FastAPI + React Migration Audit

**Project:** `zenith_v5`  
**Audit date:** 2026-07-09  
**Auditor scope:** Phase 1 — full project audit (no code changes)  
**Repository:** https://github.com/STEEL-36/chawa-smati

---

## Executive Summary

Chawa Smati is a **multi-tenant ERP SaaS** built primarily as a **Flet (Python) monolith** with ~**57,500 lines of Python** across **110 `.py` files**. Business logic is concentrated in `services/services.py` (~4,200 lines, 15 service classes). The database layer uses **SQLAlchemy 2.x** with **43 tables**, PostgreSQL RLS for tenant isolation, and imperative migrations in `database/migrations.py` (no Alembic).

A **partial FastAPI ASGI shell** already exists (`asgi_app.py`) with upload routes at `/api/v1` and Flet mounted at `/`. The migration strategy is **not a rewrite** — it is a **presentation-layer replacement** plus **HTTP API exposure** of existing services.

| Dimension | Current state | Migration complexity |
|-----------|---------------|---------------------|
| Business logic | Mature, in-process services | **Low** — reuse as-is |
| Database | 43 tables, RLS, multi-tenant | **Medium** — formalize with Alembic |
| Authentication | In-memory `AuthService` per Flet session | **High** — JWT + refresh tokens |
| API surface | 5 upload endpoints only | **High** — ~150+ endpoints needed |
| UI | 20+ Flet view modules | **High** — full React rebuild |
| JSON file stores | CRM, Restaurant, Manager Ops | **Medium** — migrate to DB/API |
| DevOps | Docker Compose (PG, Redis, MinIO, worker) | **Low** — extend for frontend/nginx |

---

## 1. Current Architecture

### 1.1 Layer diagram

```
┌─────────────────────────────────────────────────────────────────┐
│  Browser / Desktop Client                                       │
└────────────────────────────┬────────────────────────────────────┘
                             │ WebSocket + HTTP
┌────────────────────────────▼────────────────────────────────────┐
│  asgi_app.py (FastAPI + Uvicorn)                                  │
│  ├── SecurityHeadersMiddleware (rate limit, CSP, HSTS)              │
│  ├── /api/v1/uploads/*  (upload_routes.py)                        │
│  └── /  (Flet app — main.py)                                      │
└────────────────────────────┬────────────────────────────────────┘
                             │ Direct Python calls (in-process)
┌────────────────────────────▼────────────────────────────────────┐
│  services/                                                        │
│  ├── services.py     (15 service classes — all business logic)    │
│  ├── job_service.py  (background job queue)                       │
│  └── reporting.py    (canonical report schema + export)           │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│  utils/  (security, MFA, uploads, storage, audit, guards)         │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│  database/                                                        │
│  ├── db.py           (43 SQLAlchemy ORM models)                   │
│  ├── migrations.py   (imperative startup migrations)            │
│  └── tenant_context.py (ContextVar + PostgreSQL RLS)              │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│  PostgreSQL (prod) / SQLite (dev)  +  Redis  +  S3/MinIO        │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│  worker.py  (separate process — invoice PDF, upload processing) │
└─────────────────────────────────────────────────────────────────┘
```

### 1.2 Entry points

| File | Role |
|------|------|
| `main.py` | Flet app: wires all services, navigation, auth state, public QR menu |
| `asgi_app.py` | `create_asgi_app()` → FastAPI + Flet mount; `run_server()` via Uvicorn |
| `worker.py` | Polls `JobService.claim_next()` for `invoice_pdf` and `upload_process` jobs |
| `deploy/docker/entrypoint.py` | Docker: wait DB → `init_db()` → `python main.py` |

### 1.3 Key dependencies

**Runtime (`requirements.txt`):**

| Package | Version | Purpose |
|---------|---------|---------|
| flet | 0.84.0 | UI framework (to be removed) |
| sqlalchemy | ≥2.0 | ORM (keep) |
| psycopg | ≥3.2 | PostgreSQL driver (keep) |
| bcrypt | ≥4.1 | Password hashing (keep) |
| reportlab | ≥4.0 | Invoice PDF generation (keep) |
| boto3 | ≥1.34 | S3/MinIO storage (keep) |
| redis | ≥5.0 | Login rate limits, cache (keep) |
| Pillow | ≥10.0 | Image processing (keep) |
| httpx | ≥0.27 | HTTP client (keep) |
| python-multipart | ≥0.0.9 | File uploads (keep) |
| openpyxl, python-docx, python-pptx | — | Document export (keep) |

**Transitive (via Flet):** FastAPI 0.139, Uvicorn 0.50, Starlette, Pydantic — already present.

**Infrastructure (docker-compose.yml):** PostgreSQL 16, PgBouncer, Redis 7, MinIO, ClamAV (optional), app + worker services.

---

## 2. Module Inventory

### 2.1 Application modules (13 + public routes)

| # | Module | UI file | Service(s) | Storage |
|---|--------|---------|------------|---------|
| 1 | Dashboard | `ui/main_views.py` | `FinanceService`, `InventoryService` | DB |
| 2 | Manager Ops | `ui/manager_view.py` | `SalesService`, `InventoryService`, `HRService`, `AccountsService` | DB + JSON |
| 3 | Inventory | `ui/main_views.py` | `InventoryService` | DB |
| 4 | Sales | `ui/main_views.py` | `SalesService`, `InventoryService`, `InvoiceService` | DB + JSON |
| 5 | CRM | `ui/crm_view.py` | `ReportingService` | **JSON file** |
| 6 | Expenses | `ui/main_views.py` | `ExpenseService` | DB |
| 7 | Invoices | `ui/invoice_view.py` | `InvoiceService`, `InventoryService` | DB |
| 8 | My Claims | `ui/claims_view.py` | `HRService` | DB |
| 9 | Accounts | `ui/accounts_view.py` | `AccountsService`, `HRService`, `FinanceService` | DB |
| 10 | Human Resources | `ui/hr_view.py` | `HRService` | DB |
| 11 | Staff Accounts | `ui/users_view.py` | `UserManagementService`, `ExpenseLimitService`, `SalesService` | DB |
| 12 | Documents | `ui/documents_view.py` | `StaffDocumentService`, `LetterTemplateService` | DB + S3 |
| 13 | Admin Portal | `ui/settings_view.py` | `AuthService`, `UserManagementService`, `CompanyLogoService`, etc. | DB + S3 |
| 14 | Restaurant Ops | `ui/restaurant_view.py` | `InventoryService`, `SalesService`, `InvoiceService` | **JSON file** |
| 15 | Public QR Menu | `main.py` (inline) | — | **JSON file** |
| — | Landing | `ui/landing.py` | — | Static assets |
| — | Auth | `ui/auth_views.py` | `AuthService` | DB |

### 2.2 Navigation structure (`main.py` → `ALL_NAV`)

```
dashboard → manager → inventory → [restaurant] → sales → crm → expenses →
invoices → claims → accounts → hr → users → documents → settings
```

Restaurant nav is injected when `business_type` is restaurant/food.

### 2.3 Responsive shell

| Tier | Breakpoint | Chrome |
|------|------------|--------|
| Desktop | ≥1024px | 220px sidebar |
| Tablet | 600–1023px | 72px navigation rail |
| Phone | ≤599px | AppBar + bottom nav + drawer |

Files: `ui/responsive.py`, `ui/mobile_shell.py`.

---

## 3. Services Inventory

### 3.1 Service classes (`services/services.py`)

| Service | Guard module | Key responsibilities |
|---------|-------------|---------------------|
| `AuthService` | *(unguarded)* | Register, login, logout, MFA, workspace create/switch, profile |
| `UserManagementService` | `users` | CRUD staff, roles, passwords, discount settings |
| `ExpenseLimitService` | `manager` | Per-role/category spending limits |
| `InventoryService` | `inventory` | Products, stock, inter-workspace transfers |
| `SalesService` | `sales` | Sales recording, discount request workflow |
| `ExpenseService` | `expenses` | Expense CRUD with limit enforcement |
| `FinanceService` | `dashboard` | KPI summary, profit predictor, activity feed |
| `InvoiceService` | `invoices` | Invoice lifecycle, PDF sync/async |
| `AccountsService` | `accounts` | GL, journals, bills, banking, budgets, assets, documents, P&L |
| `HRService` | `hr` | Employees, payroll, leave, recruitment, claims |
| `CompanyLogoService` | `settings` | Org logo upload/retrieval |
| `StaffDocumentService` | `documents` | Staff document vault |
| `LetterTemplateService` | `hr` | HR letter templates |
| `ClaimRoutingService` | `claims` | Expense claim routing rules |

### 3.2 Supporting services

| File | Class | Purpose |
|------|-------|---------|
| `services/job_service.py` | `JobService` | PostgreSQL `SKIP LOCKED` job queue |
| `services/reporting.py` | `ReportingService` | Canonical report rows, CSV/JSON export, persistence |

### 3.3 Business logic patterns (preserve exactly)

1. **Tenant scoping:** `_org_id(auth)` on every query; `organization_id` filter
2. **RBAC:** `@guarded_service(module)` decorator on all service methods
3. **Audit:** `audit_log()` / `audit_action()` on mutations
4. **Pagination:** `get_page()` via `utils.pagination.Page`
5. **Upload pipeline:** `UploadService` → magic bytes → ClamAV → quota → ready
6. **GL integration:** Sales auto-post journal entries via `AccountsService.post_sale_journal()`

---

## 4. Database Entities

### 4.1 Table inventory (43 tables)

**Multi-tenant core:**
- `organizations`, `organization_members`

**Auth:**
- `users`, `business_profiles` (legacy)

**Operations:**
- `products`, `inventory_transfers`, `inventory_transfer_lines`
- `sales`, `discount_requests`, `expenses`
- `invoices`, `invoice_lines`

**Accounting:**
- `accounts`, `journal_entries`, `journal_lines`
- `bills`, `bank_accounts`, `bank_transactions`
- `budgets`, `assets`, `documents`

**HR:**
- `departments`, `employees`, `contracts`, `attendance`
- `leave_types`, `leave_requests`, `payroll_runs`, `payslips`
- `job_postings`, `applicants`, `appraisals`, `expense_claims`

**Documents & branding:**
- `company_logos`, `staff_documents`, `letter_templates`, `claim_routing`

**Infrastructure:**
- `expense_limits`, `report_runs`, `report_records`
- `upload_sessions`, `background_jobs`, `audit_logs`

### 4.2 Domain dataclasses (`models/models.py`)

27 dataclasses mirroring business entities. **No dataclasses** for: `organizations`, `organization_members`, `inventory_transfers`, `report_runs`, `upload_sessions`, `background_jobs`, `audit_logs`.

### 4.3 Multi-tenant patterns

| Pattern | Tables |
|---------|--------|
| `organization_id` FK | 30 tables in `TENANT_TABLES` + report_runs, upload_sessions, background_jobs, audit_logs |
| `from/to_organization_id` | `inventory_transfers` |
| Indirect via parent | `invoice_lines`, `journal_lines`, `report_records`, `inventory_transfer_lines` |
| No tenant column | `users`, `business_profiles`, child line tables |

### 4.4 Row-Level Security (PostgreSQL)

- `SET LOCAL app.current_org_id` on every transaction via SQLAlchemy hook
- `tenant_isolation` policy on 30+ tables
- Special policies: `inventory_transfers` (from OR to), `invoice_lines` (parent join), `background_jobs` (worker bypass)
- Worker sets `app.worker_mode = 'true'` to claim jobs cross-tenant

**Not RLS-protected:** `organizations`, `organization_members`, `users` — app-layer only.

---

## 5. Existing API Logic

### 5.1 REST endpoints (current)

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| GET | `/api/v1/uploads/session/{id}?token=` | Token query | Poll upload session status |
| POST | `/api/v1/uploads/session/{id}/complete` | Body token | Finalize multipart upload |
| PUT | `/api/v1/uploads/direct/{token}` | Presigned token | Direct file PUT |
| GET | `/api/v1/uploads/file/{key}?sig=&exp=` | HMAC signed URL | Serve stored file |
| GET | `/api/v1/uploads/bridge/{token}` | Token | HTML upload bridge page |

### 5.2 Middleware (`api/security_middleware.py`)

- Client IP capture (`X-Forwarded-For`)
- Rate limiting: uploads 30/min, API 120/min per IP
- Security headers: X-Content-Type-Options, X-Frame-Options, HSTS, CSP
- **No CORS** — required for separate React origin

### 5.3 Missing API (to be built)

Estimated **~150 REST endpoints** across 15 modules. All currently invoked as direct Python method calls from Flet UI.

---

## 6. Authentication Flow

### 6.1 Current flow (Flet in-process)

```
1. build_login() → auth.login(email, password, mfa_code)
2. bcrypt verify password
3. If mfa_enabled → require TOTP (custom implementation in utils/mfa.py)
4. If MFA_REQUIRED globally and not enrolled → block login
5. _apply_session_from_memberships() → select first active org
6. touch_session() → in-memory idle timer (default 8h)
7. _sync_tenant_context() → set_tenant_org_id(org_id)
8. audit_log("user.login")
```

**Critical gap:** No HTTP session cookie, no JWT. `AuthService` state lives in server memory per Flet WebSocket connection. **Cannot be shared across API requests without redesign.**

### 6.2 MFA

- Custom TOTP in `utils/mfa.py` (no pyotp dependency)
- Enrollment: `begin_mfa_enrollment()` → QR URI → `complete_mfa_enrollment(code)`
- Global enforcement via `MFA_REQUIRED` env var

### 6.3 Session policy

- `utils/session_policy.py`: idle timeout via `SESSION_TTL_SECONDS`
- Login rate limiting: Redis or in-memory (`utils/security.py`, `utils/cache.py`)

### 6.4 Target auth (Phase 6)

| Feature | Implementation |
|---------|---------------|
| Access token | JWT (short-lived, 15–30 min) |
| Refresh token | JWT or opaque token in DB (7–30 days) |
| MFA | Preserve existing TOTP logic |
| Password reset | New — email token flow |
| Tenant context | JWT claim `org_id` + middleware `SET LOCAL` |
| Session management | Refresh rotation, revoke on logout |

---

## 7. Tenant Isolation Flow

```
Request → AuthService._sync_tenant_context()
        → set_tenant_org_id(org_id)  [ContextVar]
        → SQLAlchemy after_begin hook
        → SET LOCAL app.current_org_id = '<org_id>'
        → PostgreSQL RLS filters all tenant tables
        → Service layer _org_id(auth) double-checks
```

**Super Admin override:** Not implemented — would need `app.super_admin = 'true'` session var + bypass policy.

**Migration action:** Implement `TenantMiddleware` in FastAPI that:
1. Extracts `org_id` from JWT
2. Calls `set_tenant_org_id(org_id)` before DB access
3. Clears on request end
4. Supports workspace switch via token refresh with new `org_id` claim

---

## 8. RBAC Flow

### 8.1 Roles (9)

`admin`, `manager`, `accountant`, `sales`, `inventory`, `hr`, `restaurant_cashier`, `restaurant_waiter`, `restaurant_kitchen`

### 8.2 Module access matrix

| Role | Modules |
|------|---------|
| admin | All 15 modules |
| manager | All except settings |
| accountant | dashboard, expenses, invoices, accounts, documents, claims |
| sales | dashboard, sales, crm, invoices, documents, claims, restaurant |
| inventory | dashboard, inventory, documents, claims, restaurant |
| hr | dashboard, hr, documents, claims |
| restaurant_cashier | dashboard, restaurant, sales, documents, claims |
| restaurant_waiter | dashboard, restaurant, documents, claims |
| restaurant_kitchen | dashboard, restaurant, documents, claims |

### 8.3 Enforcement layers

1. **Service layer:** `@guarded_service(module)` → `require_module_access()`
2. **Elevated ops:** `require_workspace_roles(auth, "admin", "manager")`
3. **UI layer:** `user.can_access(key)` in nav and view guards
4. **Restaurant sub-permissions:** `ROLE_RESTAURANT_PERMS` in `restaurant_view.py`

### 8.4 Dual role model

- `users.role` — global default (legacy)
- `organization_members.role` — **authoritative per workspace**

**Migration action:** API dependencies must use `organization_members.role`, not `users.role`.

---

## 9. Workflows Inventory

### 9.1 Approval workflows

| Workflow | States | Approver roles | Service |
|----------|--------|----------------|---------|
| Discount requests | pending → approved/rejected | manager, admin | `SalesService` |
| Inventory transfers | pending → approved/rejected/cancelled | manager, admin | `InventoryService` |
| Expense claims | draft → submitted → approved/rejected | manager, admin, accountant | `HRService` |
| Leave requests | pending → approved/rejected | manager, admin | `HRService` |
| Invoice lifecycle | draft → confirmed → paid/cancelled | sales, accountant | `InvoiceService` |

### 9.2 Document workflows

| Type | Flow | Service |
|------|------|---------|
| Staff documents | upload → inbox → acknowledge/archive | `StaffDocumentService` |
| Letter templates | upload → active/inactive | `LetterTemplateService` |
| Account documents | upload → vault → export/delete | `AccountsService` |
| Company logo | upload → resize → serve | `CompanyLogoService` |

### 9.3 Background jobs

| Job type | Handler | Trigger |
|----------|---------|---------|
| `invoice_pdf` | `worker.py` → ReportLab PDF | `InvoiceService.export_pdf_async()` |
| `upload_process` | `worker.py` → `UploadService.process_session()` | After upload complete |
| `report_export` | **Defined but no handler** | — |

### 9.4 JSON file workflows (migration risk)

| File pattern | Module | Data |
|-------------|--------|------|
| `uploads/crm_org_{id}.json` | CRM | Contacts, pipeline, activities |
| `uploads/restaurant_ops_org_{id}.json` | Restaurant + Public QR | Menu, tables, orders, kitchen tickets |
| `uploads/manager_ops_org_{id}.json` | Manager Ops | Checklists, handover logs |

**Migration action:** Move to `organizations.settings_json` namespaces (`crm`, `restaurant`) or dedicated DB tables with API endpoints.

---

## 10. Migration Risks

### 10.1 Critical risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| In-process auth state | API cannot authenticate without redesign | JWT + refresh token layer wrapping `AuthService` |
| JSON file stores | Data loss, no transactions, no RLS | Migrate to DB before cutting Flet |
| No Alembic | Schema drift in production | Generate initial Alembic migration from existing models |
| Nullable `organization_id` | RLS hides rows with NULL org | Backfill + enforce NOT NULL before prod cutover |
| Flet WebSocket coupling | UI state tied to server process | Stateless API + client-side state (Zustand) |
| Child tables without RLS | `invoice_lines`, `journal_lines` rely on parent | Preserve join-based RLS policies |

### 10.2 Medium risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Dual role model (`users.role` vs `organization_members.role`) | Wrong permissions in API | Always use membership role in API deps |
| Legacy `business_profiles` table | Orphan data | Deprecate after migration verification |
| Custom TOTP (no pyotp) | Portability | Keep implementation, add tests |
| `JOB_REPORT_EXPORT` no handler | Broken async reports | Implement worker handler or remove |
| Audit log immutability triggers | Block dev data cleanup | Drop triggers in dev/test only |
| Naive `datetime.now` defaults | Timezone issues | Migrate to `timezone-aware` timestamps |

### 10.3 Low risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Dead code (`show_approvals` in settings) | Confusion | Document, don't port to React |
| Landing page data-URI images | Large bundle | Serve as static assets in React |
| SQLite dev vs PostgreSQL prod | Feature parity gaps | CI tests on PostgreSQL only |

---

## 11. Target Architecture (Phase 2)

### 11.1 Proposed structure

```
zenith_v5/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI entry
│   │   ├── config.py
│   │   ├── models/              # SQLAlchemy models (from database/db.py)
│   │   ├── schemas/             # Pydantic v2 request/response
│   │   ├── api/v1/              # REST routers per module
│   │   ├── services/            # Moved from services/ (unchanged logic)
│   │   ├── auth/                # JWT, refresh, MFA endpoints
│   │   ├── middleware/          # TenantMiddleware, CORS, rate limit
│   │   └── dependencies.py      # get_db, get_current_user, require_module
│   ├── alembic/                 # Versioned migrations
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── pages/               # One page per module
│   │   ├── components/          # Shared UI (tables, forms, charts)
│   │   ├── layouts/             # AppShell, AuthLayout, PublicLayout
│   │   ├── hooks/               # useAuth, useTenant, usePagination
│   │   ├── services/            # Axios API clients
│   │   ├── contexts/            # AuthContext, ThemeContext
│   │   ├── routes/              # React Router config
│   │   └── store/               # Zustand stores
│   ├── Dockerfile
│   └── package.json
├── deployment/
│   ├── nginx/                   # Reverse proxy + SSL
│   ├── docker-compose.yml       # frontend + backend + postgres + nginx
│   └── aws/                     # EC2 deployment guide
└── migration_audit.md           # This file
```

### 11.2 Technology mapping

| Current | Target | Notes |
|---------|--------|-------|
| Flet UI | React + TypeScript + Vite | Full replacement |
| In-process calls | FastAPI REST + Axios | Service layer unchanged |
| `database/db.py` | `backend/app/models/` + Alembic | Same schema |
| `AuthService` state | JWT access + refresh tokens | Wrap existing methods |
| `ContextVar` tenant | `TenantMiddleware` | Same `SET LOCAL` hook |
| `@guarded_service` | FastAPI `Depends(require_module)` | Same RBAC rules |
| Flet file upload | Existing `/api/v1/uploads/*` + React bridge | Extend with auth header |
| `worker.py` | Same worker process | No change |
| docker-compose | Add `frontend`, `nginx` services | Extend existing |

---

## 12. Module Migration Checklist

Track progress module-by-module. Each module follows: **Audit → Model → Service → API → React page → Integration → Verify**.

| # | Module | Audit | Models | API | React | Integrated | Verified |
|---|--------|-------|--------|-----|-------|------------|----------|
| 0 | Auth & Onboarding | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 1 | Organizations / Tenants | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 2 | Dashboard | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 3 | Inventory | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 4 | Sales | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 5 | Expenses | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 6 | Invoices | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 7 | Accounts | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 8 | CRM | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 9 | HR | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 10 | Documents | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 11 | Claims | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 12 | Users / Staff | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 13 | Settings / Branding | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 14 | Manager Ops | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 15 | Restaurant POS | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 16 | Public QR Menu | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 17 | Reporting | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 18 | Landing Page | ✅ | ⬜ | — | ⬜ | ⬜ | ⬜ |
| 19 | Upload Pipeline | ✅ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |

**Recommended migration order:**

1. **Foundation:** Auth, Organizations, Tenant middleware, shared layout
2. **Core ops:** Dashboard, Inventory, Sales, Expenses
3. **Finance:** Invoices, Accounts
4. **People:** HR, Users, Claims, Documents
5. **Advanced:** CRM, Restaurant, Manager Ops, Reporting
6. **Public:** Landing page, Public QR menu
7. **Cutover:** Disable Flet mount, nginx serves React SPA

---

## 13. Reuse vs Rebuild Matrix

| Component | Action | Effort |
|-----------|--------|--------|
| `services/services.py` (all 15 classes) | **Reuse** — move to `backend/app/services/` | Low |
| `services/job_service.py` | **Reuse** as-is | Low |
| `services/reporting.py` | **Reuse** as-is | Low |
| `database/db.py` (43 models) | **Reuse** — move to `backend/app/models/` | Low |
| `database/migrations.py` | **Replace** with Alembic initial migration | Medium |
| `database/tenant_context.py` | **Reuse** — wire to FastAPI middleware | Low |
| `utils/security.py`, `mfa.py`, `audit.py` | **Reuse** | Low |
| `utils/upload_service.py`, `storage.py` | **Reuse** | Low |
| `utils/service_guard.py` | **Adapt** → FastAPI dependency injection | Medium |
| `api/upload_routes.py` | **Reuse** + add auth header | Low |
| `api/security_middleware.py` | **Reuse** + add CORS | Low |
| `worker.py` | **Reuse** as-is | Low |
| `utils/pdf_generator.py` | **Reuse** | Low |
| `models/models.py` (dataclasses) | **Reuse** as Pydantic schema basis | Low |
| All `ui/*.py` (20 files) | **Rebuild** in React | High |
| `main.py` (Flet shell) | **Remove** after cutover | — |
| JSON file stores (CRM, Restaurant) | **Migrate** to DB/API | Medium |
| `docker-compose.yml` | **Extend** (frontend, nginx) | Low |
| Tests (`tests/test_security_*.py`) | **Adapt** for API endpoints | Medium |

---

## 14. Estimated API Surface

| Module | Endpoints (est.) | Priority |
|--------|-----------------|----------|
| Auth | 12 (login, register, refresh, MFA, logout, reset) | P0 |
| Organizations | 8 (CRUD, switch, members, branding) | P0 |
| Users | 10 (CRUD, roles, passwords, discounts) | P1 |
| Dashboard | 4 (summary, activity, series, low-stock) | P1 |
| Inventory | 14 (CRUD, transfers, approve/reject) | P1 |
| Sales | 10 (create, list, discounts, approve) | P1 |
| Expenses | 6 (CRUD, totals, categories) | P1 |
| Invoices | 16 (lifecycle, lines, PDF, async job) | P1 |
| Accounts | 24 (GL, journals, bills, bank, budgets, assets, reports) | P2 |
| HR | 28 (employees, payroll, leave, recruitment, appraisals) | P2 |
| Documents | 12 (upload, inbox, templates, download) | P2 |
| Claims | 6 (submit, list, approve, routing) | P2 |
| CRM | 12 (contacts, pipeline, activities, export) | P2 |
| Restaurant | 18 (menu, tables, orders, kitchen, settlement) | P3 |
| Manager Ops | 10 (approvals queue, handover, risk) | P3 |
| Settings | 10 (profile, logo, limits, MFA, branding) | P1 |
| Reports | 6 (generate, export, list runs) | P3 |
| Uploads | 5 (existing) + 2 (create session with auth) | P0 |
| Public | 4 (QR menu, place order, order status) | P3 |
| **Total** | **~205** | |

---

## 15. Test Coverage Baseline

| Test file | Coverage area |
|-----------|--------------|
| `tests/test_security_rbac.py` | Role-based access control |
| `tests/test_security_tenant.py` | Tenant isolation |
| `tests/test_security_mfa.py` | MFA enrollment and verification |
| `tests/test_security_session.py` | Session idle timeout |
| `tests/test_security_upload.py` | Upload validation and pipeline |
| `tests/test_security_workflows.py` | Approval workflows |
| `tests/test_security_audit.py` | Audit log immutability |
| `scripts/verify_security.py` | 36 automated security checks |

**Migration action:** Port existing pytest suite to hit REST endpoints instead of direct service calls. Target ≥80% API coverage before Flet cutover.

---

## 16. Security Posture (preserve)

| Control | Current | Must preserve in API |
|---------|---------|---------------------|
| bcrypt password hashing | ✅ | ✅ |
| MFA (TOTP) | ✅ | ✅ |
| Login rate limiting | ✅ | ✅ |
| RBAC (9 roles, 15 modules) | ✅ | ✅ |
| Tenant isolation (RLS + app layer) | ✅ | ✅ |
| Audit log immutability | ✅ | ✅ |
| Upload magic-byte validation | ✅ | ✅ |
| ClamAV virus scan | ✅ | ✅ |
| Signed download URLs | ✅ | ✅ |
| Signed restaurant QR tokens | ✅ | ✅ |
| CSP / security headers | ✅ | ✅ |
| Path traversal prevention | ✅ | ✅ |
| Service guard decorator | ✅ | ✅ (as FastAPI deps) |

---

## 17. Next Steps

**Phase 1 complete.** This audit document is the foundation for all subsequent phases.

**Immediate next actions (Phase 2–3):**

1. Scaffold `backend/` and `frontend/` directory structure
2. Move `database/db.py` models → `backend/app/models/`
3. Initialize Alembic with baseline migration from current schema
4. Move `services/` → `backend/app/services/` (no logic changes)
5. Implement `backend/app/auth/` with JWT wrapping existing `AuthService`
6. Implement `TenantMiddleware` wiring `tenant_context.py`
7. Build Auth API endpoints (login, register, refresh, MFA)
8. Scaffold React app with MUI, React Router, TanStack Query, Zustand
9. Build Auth pages (login, register, onboarding) as first React module
10. Begin module-by-module migration per checklist (Section 12)

**Do not remove Flet until all 19 modules are verified on React.**

---

*Generated as Phase 1 deliverable. No application code was modified during this audit.*
