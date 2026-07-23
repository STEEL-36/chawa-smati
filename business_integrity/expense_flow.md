# Expense Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** Creating an operational cash expense (`POST /api/v1/expenses`).
*   **Approval Gate:**
    *   Expense checking checks limits in `ExpenseLimitService.check_limit()` using rules stored in `ExpenseLimitRow`.
    *   If the transaction amount exceeds category, daily, monthly, or yearly thresholds, the system blocks creation with a `ValueError`.
*   **Database Tables Affected:**
    *   `expenses` (`ExpenseRow`): Stores transaction details.
    *   `expense_limits` (`ExpenseLimitRow`): Read-only lookups.
*   **Services Called:**
    *   `ExpenseService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   `ExpenseLimitService` (rule validator)
*   **Journals Posted:** **NONE**. Creating an operational expense does not post balanced journal entries (debits/credits) to the General Ledger.
*   **Inventory Movements:** None.
*   **CRM Updates:** None.
*   **Dashboard Updates:** Adds to expense counts, categories breakdown charts, and monthly totals.
*   **Reports Affected:** Dashboard KPI summary charts. The General Ledger trial balance and balance sheet remain unaffected, which can result in reporting mismatches.

---

## 2. Integration Status & Analysis

### Connected Modules
*   **Expenses → Expense Limits:** Enforces limits per category and role before writing records.
*   **Expenses → Dashboard:** Updates operational expenditure totals.

### Missing Connections
*   **Expenses → Accounts (Ledger Mismatch):** Expenses booked in `ExpenseService.add_expense()` do not generate `JournalEntryRow` or `JournalLineRow` records in the General Ledger. This isolates these operational expenses from the chart of accounts codes (e.g. Cash and Expense accounts are not updated), creating a ledger reconciliation mismatch.
*   **Expenses → Budgets:** Creating an operational expense does not validate against or decrement limits defined in `BudgetRow` budgets.

### Partial Connections
*   **Reimbursement Claims:** Self-service claims submitted via `claims.py` are saved in `ExpenseClaimRow` and transition status to `"approved"`, but they are not automatically posted to `ExpenseRow` or translated to ledger cash payouts.

### Unused Tables
*   **`budgets` (`BudgetRow`):** Budget records can be created, updated, and deleted through the Accounts router, but they are not queried or integrated with expense limit checks or accounting statements.

### Unused Services
*   Budget-related lookup methods in `AccountsService` are unused.

### Orphaned Data Paths
*   **Operational Expense Entries:** Expense rows exist without matching financial double-entry ledger adjustments.
*   **`ExpenseClaimRow.approved_by`:** Field is updated, but it is not linked to payments or cash accounts.
