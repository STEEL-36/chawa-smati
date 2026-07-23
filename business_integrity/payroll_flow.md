# Payroll Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** Creating a payroll run (`HRService.create_payroll()`).
*   **Payslips Cycle:**
    *   Generates employee payslips (`generate_payslips()`).
    *   Fetches active employees, reads their basic `salary` from their profile or contract, calculates net pay, and inserts `PayslipRow` records.
    *   Saves the sum of salaries in `pr.total` and marks the payroll run status `"confirmed"`.
*   **Database Tables Affected:**
    *   `payroll_runs`
    *   `payslips`
*   **Services Called:**
    *   `HRService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **Journals Posted:** **NONE**. Confirming or generating payroll does not generate double-entry entries in the General Ledger.
*   **Inventory Movements:** None.
*   **CRM Updates:** None.
*   **Dashboard Updates:** Active employee salaries are pulled by `FinanceService.required_profit_predictor` to calculate the baseline monthly required profit.
*   **Reports Affected:** Payslip registers.

---

## 2. Integration Status & Analysis

### Connected Modules
*   **Payroll → Dashboard:** Active salaries feed into the required profit predictor on `/api/v1/dashboard`.

### Missing Connections
*   **Payroll → Accounts (Unrecorded Operational Overhead):** Confirming payroll runs does not post salary expenses or cash credits to the General Ledger. This isolates the payroll module from the accounting module, leaving payroll expenditures unrecorded in the GL.

### Partial Connections
*   **Dashboard Profit Predictor:** The baseline required profit calculation is based on active employee salaries, but these figures are not reconciled with actual payments.

### Unused Tables
*   None.

### Unused Services
*   None.

### Orphaned Data Paths
*   **Payslip Salary Metadata:** Basic salaries in enqueued payslip lines function as metadata without integrations with actual payments, bank accounts, or double-entry accounting.
