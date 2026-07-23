# Platform Audit — Database Structure

**Codebase:** `zenith_v5`  
**ORM source:** `database/db.py`  
**Schema docs:** `migration/database.md`, `migration/database_inventory.md`  
**Audit date:** 2026-07-11

---

## Executive Summary

The database implements **multi-tenant workspace isolation** via `organizations` + `organization_members` + `organization_id` on business tables. There is **no separate SaaS platform schema**: no `platform_users`, `tenants`, `workspaces`, `subscriptions`, `plans`, or `billing` tables.

The word **"platform"** in `backend/app/models/platform.py` refers to **operational infrastructure** (audit logs, background jobs, report runs, upload sessions) — not a SaaS control plane.

---

## Core Identity & Tenancy Tables

### `users`

| Field | Purpose |
|-------|---------|
| `id`, `full_name`, `email`, `password_hash` | Global user identity (one row per person) |
| `role` | Legacy/default workspace role on user row (superseded by membership role) |
| `is_active` | Global account active flag |
| `mfa_secret`, `mfa_enabled` | MFA |
| `discount_percentage`, `discount_enabled` | Sales discount settings |

**Relationships:**
- One user → many `organization_members`
- Referenced by nearly all operational tables via `user_id` / `uploaded_by`

**Used by:**
- `backend/app/api/v1/auth.py` — login, register, MFA
- `backend/app/auth/session.py` — JWT hydration
- `services/services.py` — `AuthService`, `UserManagementService`
- `database/db.py` — `UserRow`

**SaaS note:** This is the **only** user table. Platform operators are not modeled separately.

---

### `organizations` (tenant / workspace)

| Field | Purpose |
|-------|---------|
| `id`, `name`, `slug` | Tenant identity |
| `business_type`, `currency`, `timezone`, `vat_percent` | Workspace profile |
| `default_invoice_due_days` | Invoice defaults |
| `is_active` | Workspace suspension flag (**column exists; no admin API uses it**) |
| `settings_json` | JSON blob: branding, CRM, restaurant, **storage quota/usage** |

**Relationships:**
- Parent of all tenant-scoped business data via `organization_id`
- One org → many `organization_members`

**Used by:**
- `services/services.py` — workspace create/switch
- `backend/app/api/v1/organizations.py` — `GET /organizations/mine` only
- `utils/upload_quota.py` — per-tenant storage quota in `settings_json`
- `database/tenant_context.py` + `database/migrations.py` — RLS

**SaaS note:** Tenant = organization. No separate `tenants` or `workspaces` table.

---

### `organization_members`

| Field | Purpose |
|-------|---------|
| `organization_id`, `user_id` | Membership link (unique per pair) |
| `role` | Workspace role: `admin`, `manager`, `sales`, etc. |
| `is_active` | Per-workspace membership active flag |

**Relationships:**
- FK → `organizations`, `users`
- Defines effective role for JWT and RBAC

**Used by:**
- `backend/app/auth/session.py` — membership validation on every request
- `services/services.py` — user invite/create, role changes, toggle active
- `models/models.py` — `ROLES`, `ROLE_ACCESS`

---

### `business_profiles` (legacy)

| Field | Purpose |
|-------|---------|
| `user_id`, `business_name`, `business_type`, `currency`, `vat_percent` | Pre-multi-tenant one-to-one profile |

**Relationships:** FK → `users`  
**Used by:** Legacy migration path; superseded by `organizations` + `organization_members`  
**SaaS note:** Not used for platform ownership.

---

## Billing / Subscription Tables

| Table | Status |
|-------|--------|
| `subscriptions` | **Does not exist** |
| `plans` | **Does not exist** |
| `billing` (platform) | **Does not exist** |
| `invoices` | **Exists** — customer invoices inside a tenant (ERP billing), not SaaS subscription billing |

**Quasi-plan data:**
- `organizations.settings_json` → `storage_quota_bytes`, `storage_quota_mb`, `storage_bytes_used`  
- Managed by `utils/upload_quota.py` (per-tenant storage only)

**Marketing plans** exist only in `frontend/src/pages/LandingPage.tsx` (`PLANS` constant) — not persisted.

---

## Operational "Platform" Tables

These are **tenant-scoped or global infrastructure**, not SaaS operator tables.

### `audit_logs`

| Field | Purpose |
|-------|---------|
| `organization_id`, `user_id`, `action`, `resource_type`, `resource_id`, `details`, `ip_address` | Append-only security trail |

**Relationships:** Optional FK to `organizations`, `users`  
**Used by:** `utils/audit.py`, `services/services.py`, `database/migrations.py` (immutability triggers)  
**SaaS note:** Write-only from app code; **no API to list/query audit logs for admins**.

### `background_jobs`

**Purpose:** Async worker queue  
**Used by:** Upload processing, report generation

### `upload_sessions`

**Purpose:** Chunked/resumable uploads  
**Used by:** `backend/app/api/v1/uploads.py`

### `report_runs`, `report_records`

**Purpose:** Generated business reports per tenant  
**Used by:** `services/reporting.py`, `backend/app/api/v1/reports.py`

---

## All Tables by Domain (43 total)

Source: `migration/database.md`, `database/db.py`

### Tenancy & Auth
| Table | Purpose | Relationships | Used by |
|-------|---------|---------------|---------|
| `organizations` | Tenant workspace | → members, all business tables | Auth, all services |
| `organization_members` | User↔org membership + role | FK org, user | Auth, users API |
| `users` | Global identity | → members | Auth, users API |
| `business_profiles` | Legacy profile | FK user | Migration only |

### Operations
| Table | Purpose | Used by |
|-------|---------|---------|
| `products` | Inventory catalog | `InventoryService` |
| `inventory_transfers`, `inventory_transfer_lines` | Stock transfers | Inventory |
| `sales` | POS / sales records | `SalesService` |
| `discount_requests` | Manager approval workflow | Sales, users API |
| `expenses` | Expense tracking | `ExpenseService` |
| `expense_limits` | Per-role/user spend caps | Users, settings |

### Finance (tenant ERP)
| Table | Purpose | Used by |
|-------|---------|---------|
| `invoices`, `invoice_lines` | Customer invoicing | `InvoiceService` |
| `accounts`, `journal_entries`, `journal_lines` | GL / accounting | `AccountsService` |
| `bills` | AP bills | Accounts |
| `bank_accounts`, `bank_transactions` | Banking | Accounts |
| `budgets`, `assets` | Budgets & fixed assets | Accounts |

### HR
| Table | Purpose | Used by |
|-------|---------|---------|
| `departments` | Org structure | `HRService`, hr API |
| `employees` | Staff records | HR |
| `contracts`, `attendance` | HR ops | HR |
| `leave_types`, `leave_requests` | Leave management | HR |
| `payroll_runs`, `payslips` | Payroll | HR |
| `job_postings`, `applicants`, `appraisals` | Recruitment & performance | HR |

### Documents & Claims
| Table | Purpose | Used by |
|-------|---------|---------|
| `documents` | File metadata | Documents API |
| `expense_claims` | Reimbursement claims | Claims API |
| `company_logos` | Uploaded company logo | `CompanyLogoService` |
| `staff_documents`, `letter_templates` | HR docs | Documents |
| `claim_routing` | Approval routing rules | Settings API |

### Infrastructure ("platform" in code, not SaaS)
| Table | Purpose | Used by |
|-------|---------|---------|
| `audit_logs` | Security audit trail | `utils/audit.py` |
| `background_jobs` | Worker queue | Worker |
| `upload_sessions` | Upload pipeline | Uploads API |
| `report_runs`, `report_records` | Report generation | Reports API |

---

## Non-SQL Tenant Data

| Store | Purpose | Used by |
|-------|---------|---------|
| `organizations.settings_json` | Branding, CRM config, restaurant, quotas | Settings, upload quota |
| `data/restaurant/{org_id}.json` | Restaurant tables/orders (legacy fallback) | `RestaurantService` |
| `data/crm/{org_id}.json` | CRM data | CRM service |
| `uploads/` / object storage | Files, logos, PDFs | Upload service |

---

## Isolation Mechanisms

| Layer | File | Mechanism |
|-------|------|-----------|
| Application | `services/services.py` | `_org_id(auth)` on queries |
| Session | `database/tenant_context.py` | `ContextVar` for current org |
| PostgreSQL RLS | `database/migrations.py` | `SET LOCAL app.current_org_id` |
| Tests | `tests/test_security_tenant.py` | Cross-tenant delete blocked |

---

## Missing SaaS Schema (Gap)

To operate as a true multi-tenant SaaS platform, the following tables would typically be required and are **absent**:

- `platform_users` (or equivalent)
- `platform_roles` / `platform_permissions`
- `subscriptions`, `plans`, `plan_features`
- `billing_accounts`, `invoices` (SaaS), `payment_methods`
- `tenant_lifecycle_events` (suspend, activate, delete)
- `impersonation_sessions`
- `platform_audit_logs` (cross-tenant operator actions)
