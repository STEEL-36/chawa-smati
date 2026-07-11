# Database Schema

**Engine:** SQLAlchemy 2.0 (`database/db.py`)  
**Tables:** 43  
**Tenancy:** `organization_id` on all business tables + PostgreSQL RLS

## ERD (core entities)

```mermaid
erDiagram
    organizations ||--o{ organization_members : has
    users ||--o{ organization_members : belongs
    organizations ||--o{ products : owns
    organizations ||--o{ sales : owns
    organizations ||--o{ expenses : owns
    organizations ||--o{ invoices : owns
    organizations ||--o{ accounts : owns
    organizations ||--o{ employees : owns
    organizations ||--o{ audit_logs : owns

    users {
        int id PK
        string email UK
        string password_hash
        string role
        bool mfa_enabled
    }

    organizations {
        int id PK
        string name
        string slug UK
        string business_type
    }

    products {
        int id PK
        int organization_id FK
        string name
        float price
        int stock
    }

    sales {
        int id PK
        int organization_id FK
        float total
        datetime created_at
    }

    invoices {
        int id PK
        int organization_id FK
        string customer_name
        float total
        string status
    }

    accounts {
        int id PK
        int organization_id FK
        string code
        string name
        string type
    }

    employees {
        int id PK
        int organization_id FK
        string first_name
        string last_name
    }
```

## Table Groups

### Tenancy & Auth
`organizations`, `organization_members`, `users`, `business_profiles` (legacy)

### Operations
`products`, `inventory_transfers`, `inventory_transfer_lines`, `sales`, `discount_requests`, `expenses`, `expense_limits`

### Finance
`invoices`, `invoice_lines`, `accounts`, `journal_entries`, `journal_lines`, `bills`, `bank_accounts`, `bank_transactions`, `budgets`, `assets`

### HR
`departments`, `employees`, `contracts`, `attendance`, `leave_types`, `leave_requests`, `payroll_runs`, `payslips`, `job_postings`, `applicants`, `appraisals`

### Documents & Claims
`documents`, `expense_claims`, `company_logos`, `staff_documents`, `letter_templates`, `claim_routing`

### Platform
`report_runs`, `report_records`, `upload_sessions`, `background_jobs`, `audit_logs`

## Migrations

| Tool | Purpose |
|------|---------|
| `database/migrations.py` | Imperative startup migrations (RLS, indexes, MFA) |
| `backend/alembic/` | Alembic scaffold — stamp existing DBs with `001_baseline` |
| `utils/migrate_sqlite_to_postgres.py` | One-time SQLite → PostgreSQL data import |

## Model Organization

`backend/app/models/` — domain modules re-exporting ORM classes:
`organization`, `user`, `inventory`, `sales`, `finance`, `invoicing`, `hr`, `documents`, `platform`

## Non-SQL Stores

- **Restaurant:** `data/restaurant/{org_id}.json`
- **CRM:** `data/crm/{org_id}.json`
