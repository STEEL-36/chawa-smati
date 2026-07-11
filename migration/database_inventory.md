# Database Inventory

**ORM source (reference):** `database/db.py`  
**Migrations (reference):** imperative `database/migrations.py`  
**Target:** PostgreSQL + Alembic (baseline must preserve semantics)

---

## 1. Engine rules

| Env | Engine |
|-----|--------|
| Local Flet default | SQLite `zenith.db` |
| Production | PostgreSQL required (`DATABASE_URL`) |
| Target Docker | PostgreSQL 16 |

---

## 2. Core tenancy

| Table | Purpose |
|-------|---------|
| `organizations` | Workspace (name, slug, business_type, currency, timezone, VAT, settings_json) |
| `organization_members` | user↔org, role, is_active |
| `users` | Global identity, password hash, MFA |
| `business_profiles` | Legacy; session profile projected from org |

---

## 3. Operations

| Table | Module |
|-------|--------|
| `products` | inventory |
| `inventory_transfers`, `inventory_transfer_lines` | inventory |
| `sales` | sales |
| `discount_requests` | sales / manager |
| `expenses` | expenses |
| `expense_limits` | users / accounts / settings |

---

## 4. Finance

| Table | Module |
|-------|--------|
| `invoices`, `invoice_lines` | invoices |
| `accounts`, `journal_entries`, `journal_lines` | accounts |
| `bills` | accounts |
| `bank_accounts`, `bank_transactions` | accounts |
| `budgets`, `assets` | accounts |
| `documents` | accounts documents |

---

## 5. HR

| Table | Module |
|-------|--------|
| `departments`, `employees`, `contracts` | hr |
| `attendance`, `leave_types`, `leave_requests` | hr |
| `payroll_runs`, `payslips` | hr |
| `job_postings`, `applicants`, `appraisals` | hr |
| `expense_claims` | claims / hr / accounts |

---

## 6. Documents & admin

| Table | Module |
|-------|--------|
| `company_logos` | settings |
| `staff_documents` | documents |
| `letter_templates` | documents |
| `claim_routing` | settings |

---

## 7. Platform

| Table | Purpose |
|-------|---------|
| `report_runs`, `report_records` | reporting |
| `upload_sessions` | uploads |
| `background_jobs` | worker |
| `audit_logs` | audit (immutable) |

---

## 8. Non-SQL stores (preserve behavior)

| Store | Contents |
|-------|----------|
| `organizations.settings_json` | CRM, restaurant, branding |
| `uploads/restaurant_ops_org_{id}.json` | Legacy restaurant fallback |
| Object storage / local `uploads/` | Logos, docs, PDFs |

---

## 9. Isolation

- App: `_org_id(auth)` on all tenant queries  
- Postgres: RLS policies + `SET LOCAL app.current_org_id`  
- Worker: bypass via `app.worker_mode` when required  

---

## 10. Alembic target

Baseline migration must create the same tables/constraints/indexes as `Base.metadata` + `migrations.py` helpers. Do not drop columns used by Flet services.
