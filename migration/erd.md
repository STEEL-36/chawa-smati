# Entity Relationship Diagram

**Database:** PostgreSQL (production) / SQLite (dev)  
**ORM:** SQLAlchemy 2.0 — `database/db.py`  
**Tables:** 43  
**Tenancy:** `organization_id` FK on all business tables

---

## Core Tenancy

```mermaid
erDiagram
    organizations ||--o{ organization_members : has
    users ||--o{ organization_members : belongs
    organizations {
        int id PK
        string name
        string slug UK
        string business_type
        bool is_active
        datetime created_at
    }
    users {
        int id PK
        string email UK
        string password_hash
        string role
        bool is_active
        bool mfa_enabled
        string mfa_secret
    }
    organization_members {
        int id PK
        int organization_id FK
        int user_id FK
        string role
        bool is_active
    }
```

---

## Operations

```mermaid
erDiagram
    organizations ||--o{ products : owns
    organizations ||--o{ sales : owns
    organizations ||--o{ expenses : owns
    organizations ||--o{ expense_limits : owns
    products ||--o{ inventory_transfer_lines : contains
    inventory_transfers ||--o{ inventory_transfer_lines : has
    organizations ||--o{ inventory_transfers : owns
    sales ||--o{ discount_requests : may_have

    products {
        int id PK
        int organization_id FK
        string name
        float price
        int stock
        string sku
    }
    sales {
        int id PK
        int organization_id FK
        float total
        string payment_method
        datetime created_at
    }
    expenses {
        int id PK
        int organization_id FK
        string category
        float amount
        datetime created_at
    }
```

---

## Finance & Accounting

```mermaid
erDiagram
    organizations ||--o{ invoices : owns
    invoices ||--o{ invoice_lines : contains
    organizations ||--o{ accounts : owns
    organizations ||--o{ journal_entries : owns
    journal_entries ||--o{ journal_lines : contains
    journal_lines }o--|| accounts : references
    organizations ||--o{ bills : owns
    organizations ||--o{ bank_accounts : owns
    bank_accounts ||--o{ bank_transactions : has
    organizations ||--o{ budgets : owns
    organizations ||--o{ assets : owns

    accounts {
        int id PK
        int organization_id FK
        string code
        string name
        string type
        float balance
    }
    journal_entries {
        int id PK
        int organization_id FK
        string reference
        datetime entry_date
    }
    invoices {
        int id PK
        int organization_id FK
        string customer_name
        float total
        string status
    }
```

---

## Human Resources

```mermaid
erDiagram
    organizations ||--o{ departments : owns
    departments ||--o{ employees : contains
    employees ||--o{ contracts : has
    employees ||--o{ attendance : logs
    employees ||--o{ leave_requests : submits
    leave_types ||--o{ leave_requests : categorizes
    organizations ||--o{ payroll_runs : runs
    payroll_runs ||--o{ payslips : generates
    organizations ||--o{ job_postings : posts
    job_postings ||--o{ applicants : receives

    employees {
        int id PK
        int organization_id FK
        int department_id FK
        string first_name
        string last_name
        string email
        string status
    }
```

---

## Documents, Claims & Platform

```mermaid
erDiagram
    organizations ||--o{ expense_claims : owns
    organizations ||--o{ staff_documents : owns
    organizations ||--o{ company_logos : owns
    organizations ||--o{ letter_templates : owns
    organizations ||--o{ claim_routing : configures
    organizations ||--o{ report_runs : generates
    report_runs ||--o{ report_records : contains
    organizations ||--o{ upload_sessions : owns
    organizations ||--o{ background_jobs : queues
    organizations ||--o{ audit_logs : logs

    audit_logs {
        int id PK
        int organization_id FK
        int user_id FK
        string action
        string resource_type
        string resource_id
        datetime created_at
    }
```

---

## Non-SQL Data Stores

| Domain | Storage | Path |
|--------|---------|------|
| Restaurant POS | JSON per org | `data/restaurant/{org_id}.json` |
| CRM | JSON per org | `data/crm/{org_id}.json` |

---

## Constraints & Indexes (preserved)

- `UniqueConstraint("organization_id", "name")` on products
- `organization_id` indexed on all tenant tables
- PostgreSQL RLS policies via `database/migrations.py` → `ensure_postgres_rls()`
- MFA columns via `ensure_mfa_columns()`
- Audit immutability triggers

---

## Model Files

| Domain | `backend/app/models/` |
|--------|----------------------|
| Tenancy | `organization.py`, `user.py` |
| Operations | `inventory.py`, `sales.py` |
| Finance | `finance.py`, `invoicing.py` |
| HR | `hr.py` |
| Docs/Claims | `documents.py` |
| Platform | `platform.py` |

Source of truth remains `database/db.py` — model files re-export for API layer organization.
