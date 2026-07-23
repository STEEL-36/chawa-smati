# Database Technical Inventory

## 1. Database Model Definitions
All database tables are mapped via SQLAlchemy's Declarative Base in [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py).

### Core Tenant Abstraction
*   `organizations` (`OrganizationRow`): Holds SaaS workspaces metadata.
*   `organization_members` (`OrganizationMemberRow`): Connects users to organizations.
*   `users` (`UserRow`): Tenant staff users.

### Operations Module (Sales & Restaurant)
*   `products` (`ProductRow`): Inventory items.
*   `inventory_movements` (`InventoryMovementRow`): Audit trace of stock shifts.
*   `sales` (`SaleRow`): Sales ledger records.
*   `discount_requests` (`DiscountRequestRow`): Staff price override request queues.
*   `inventory_transfers` (`InventoryTransferRow`): Legacy cross-tenant stock movements.
*   `inventory_transfer_lines` (`InventoryTransferLineRow`): Items inside transfers.
*   `inventory_transfer_requests` (`InventoryTransferRequestRow`): Tokenized transfers.
*   `inventory_transfer_request_items` (`InventoryTransferRequestItemRow`): Items inside tokenized transfers.
*   `inventory_transfer_audit` (`InventoryTransferAuditRow`): Audit logs of transfers.

### Financial Module (Accounts & Expenses)
*   `accounts` (`AccountRow`): Chart of accounts codes.
*   `journal_entries` (`JournalEntryRow`): Double-entry transactional envelope.
*   `journal_lines` (`JournalLineRow`): Debit/Credit splits.
*   `bills` (`BillRow`): Vendor purchase invoices.
*   `bank_accounts` (`BankAccountRow`): Connected cash ledgers.
*   `bank_transactions` (`BankTransactionRow`): Imports records from bank.
*   `budgets` (`BudgetRow`): Fiscal caps.
*   `assets` (`AssetRow`): Capital investments.
*   `expense_claims` (`ExpenseClaimRow`): Reimbursements.

### HR Module
*   `departments` (`DepartmentRow`): Department profiles.
*   `employees` (`EmployeeRow`): Employee profile details.
*   `contracts` (`ContractRow`): Employment contracts.
*   `attendances` (`AttendanceRow`): Check-in logs.
*   `leave_types` (`LeaveTypeRow`): Leave types definition.
*   `leave_requests` (`LeaveRequestRow`): Leave request approvals.
*   `payroll_runs` (`PayrollRunRow`): Monthly payroll execution.
*   `payslips` (`PayslipRow`): Itemized salary sheets.
*   `job_postings` (`JobPostingRow`): Recruit posts.
*   `applicants` (`ApplicantRow`): Applicant records.
*   `appraisals` (`AppraisalRow`): Performance reviews.

### SaaS Control Plane Module
*   `platform_users` (`PlatformUserRow`): Operator profiles.
*   `platform_sessions` (`PlatformSessionRow`): Session revoke checkers.
*   `platform_audit_logs` (`PlatformAuditLogRow`): Command center activity audits.
*   `plans` (`PlanRow`): Subscription product plans.
*   `subscriptions` (`SubscriptionRow`): Tenant subscriptions.
*   `tenant_status` (`TenantStatusRow`): Trial/suspension state trackers.
*   `tenant_usage` (`TenantUsageRow`): Storage/user metrics trackers.
*   `tenant_billing_profiles` (`TenantBillingProfileRow`): Billing defaults.
*   `payments` (`PaymentRow`): SaaS subscription payments.
*   `platform_impersonation_sessions` (`PlatformImpersonationSessionRow`): Operator access tracks.

### System Infrastructure Module
*   `background_jobs` (`JobRow`): PostgreSQL claimed tasks.
*   `documents` (`DocumentRow`): Cloud file attachments tracking.
*   `audit_logs` (`AuditLogRow`): Tenant-level operation audit trails.
*   `upload_sessions` (`UploadSessionRow`): File upload progress indicators.

---

## 2. Table Schemas, Relationships, & Indexes
*   **Primary Keys:** All tables use integer auto-increment primary keys named `id`.
*   **Foreign Keys:** Mapped using SQLAlchemy `ForeignKey` constraints with cascade delete constraints enabled where relevant (e.g. `entry_id` -> `journal_entries.id`).
*   **Indexes:**
    *   `ix_users_email` (unique index on `users.email`).
    *   `ix_platform_sessions_user` (composite index on `platform_sessions(platform_user_id, created_at)`).
    *   `ix_payments_org_created` (composite index on `payments(organization_id, created_at)`).
    *   `ix_audit_logs_org_created` (composite index on `audit_logs(organization_id, created_at)`).

---

## 3. SQL Row-Level Security (RLS) Triggers
PostgreSQL-side row isolation is declared in DDL scripts inside [database/migrations.py](file:///E:/deskreen-master/zenith_v5/database/migrations.py).
*   **Connection Integration:** Connection listener `_install_rls_session_hook` in [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py) catches the `after_begin` transaction event and sets session config `app.current_org_id` value dynamically.
*   **RLS Policies:**
    *   `ALTER TABLE <name> ENABLE ROW LEVEL SECURITY;`
    *   `CREATE POLICY tenant_isolation ON <name> USING (organization_id IS NOT NULL AND organization_id = app_current_org_id());`
