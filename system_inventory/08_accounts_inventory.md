# Accounts Technical Inventory

## 1. Database Tables
*   `accounts`: Chart of accounts.
    *   **Columns:** `id`, `organization_id`, `code`, `name`, `type` ("asset", "liability", "equity", "revenue", "expense"), `is_active`, `created_at`
*   `journal_entries`: Transaction envelopes.
    *   **Columns:** `id`, `organization_id`, `reference`, `date`, `description`, `created_at`, `created_by`
*   `journal_lines`: Double-entry splits.
    *   **Columns:** `id`, `entry_id` (FK `journal_entries.id`), `account_id` (FK `accounts.id`), `label`, `debit`, `credit`
*   `bills`: Vendor invoices.
    *   **Columns:** `id`, `organization_id`, `bill_number`, `vendor_name`, `amount`, `status` ("Draft", "Paid"), `due_date`, `created_at`
*   `bank_accounts`: Linked accounts.
    *   **Columns:** `id`, `organization_id`, `account_name`, `account_number`, `bank_name`, `balance`
*   `bank_transactions`: Bank statements imports.
    *   **Columns:** `id`, `bank_account_id` (FK `bank_accounts.id`), `date`, `description`, `amount`, `reference`, `reconciled`

---

## 2. Services & APIs
*   **Accounts Service:** `AccountsService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **Accounts API Router:** [backend/app/api/v1/accounts.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/accounts.py)
*   **Routes:**
    *   `GET /api/v1/accounts` -> `list_accounts()`
    *   `POST /api/v1/accounts` -> `create_account()`
    *   `GET /api/v1/accounts/journals` -> `list_journals()`
    *   `POST /api/v1/accounts/journals` -> `create_journal_entry()`
    *   `GET /api/v1/accounts/trial-balance` -> `trial_balance()`
    *   `GET /api/v1/accounts/balance-sheet` -> `balance_sheet()`
    *   `GET /api/v1/accounts/profit-loss` -> `profit_and_loss()`

---

## 3. Financial Mechanics

### Chart of Accounts & Seed Codes
The system requires standard accounts for automation. Seeding is done by `seed_org_defaults_session` in [database/migrations.py](file:///E:/deskreen-master/zenith_v5/database/migrations.py). Default seeded account codes:
*   `1000`: Cash (Asset)
*   `1100`: Accounts Receivable (Asset)
*   `1200`: Inventory (Asset)
*   `2000`: Accounts Payable (Liability)
*   `2100`: VAT Payable (Liability)
*   `3000`: Retained Earnings (Equity)
*   `4000`: Sales Revenue (Revenue)
*   `5000`: Cost of Goods Sold (Expense)

### Double-Entry Validation
In `AccountsService.create_journal_entry(reference, date, description, lines, created_by)`:
*   Debits and Credits must balance: `sum(debits) == sum(credits)` (tolerance margin `0.001`).
*   Lines count must be `>= 2`.

---

## 4. Reports & Financial Statements
All financial report calculations are implemented in `AccountsService`:

*   **Trial Balance (`get_trial_balance()`):** Sums debits and credits per account from all `journal_lines` across the organization.
*   **Profit & Loss (`get_profit_loss(start_date, end_date)`):**
    *   **Revenue:** Sums net credits (Credit - Debit) for accounts of type `revenue`.
    *   **Expenses:** Sums net debits (Debit - Credit) for accounts of type `expense`.
    *   **Net Income:** Calculated as `Revenue - Expenses`.
*   **Balance Sheet (`get_balance_sheet(as_of_date)`):**
    *   **Assets:** Accumulates net debits (Debit - Credit) for accounts of type `asset`.
    *   **Liabilities:** Accumulates net credits (Credit - Debit) for accounts of type `liability`.
    *   **Equity:** Accumulates net credits (Credit - Debit) for accounts of type `equity`.
    *   **Retained Earnings Calculation:** Integrates Net Income dynamically into Retained Earnings.
    *   **Accounting Equation Verification:** Assures `Assets = Liabilities + Equity`.
*   **Ledger Reports:** Extracted via `BusinessReportService` in [services/business_reports.py](file:///E:/deskreen-master/zenith_v5/services/business_reports.py).
