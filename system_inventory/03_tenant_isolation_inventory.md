# Tenant Isolation Technical Inventory

## 1. Organization Models
*   **Tenant Tables:**
    *   **Table:** `organizations`
        *   **File:** [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py)
        *   **Class:** `OrganizationRow`
        *   **Fields:** `id`, `name`, `slug`, `business_type`, `currency`, `timezone`, `vat_percent`, `default_invoice_due_days`, `is_active`, `settings_json`
    *   **Table:** `organization_members`
        *   **File:** [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py)
        *   **Class:** `OrganizationMemberRow`
        *   **Fields:** `id`, `organization_id` (FK `organizations.id`), `user_id` (FK `users.id`), `role`, `is_active`

---

## 2. Tenant Context
*   **Context Storage:**
    *   **File:** [database/tenant_context.py](file:///E:/deskreen-master/zenith_v5/database/tenant_context.py)
    *   **Variables:** `_tenant_org_id: ContextVar[int | None]`
    *   **Functions:**
        *   `set_tenant_org_id(org_id: int | None)`
        *   `get_tenant_org_id() -> int | None`
        *   `clear_tenant_org_id()`

---

## 3. Tenant Middleware
*   **FastAPI Request Cleanup Middleware:**
    *   **File:** [backend/app/middleware/tenant.py](file:///E:/deskreen-master/zenith_v5/backend/app/middleware/tenant.py)
    *   **Class:** `TenantContextMiddleware(BaseHTTPMiddleware)`
    *   **Function:** `dispatch(request: Request, call_next)`
    *   **Action:** Intercepts request cycle and ensures `clear_tenant_org_id()` is called in a `finally` block to avoid leakage across thread-local/async contexts.

---

## 4. Row-Level Security (RLS) Policies
*   **DDL and Migration Implementation:**
    *   **File:** [database/migrations.py](file:///E:/deskreen-master/zenith_v5/database/migrations.py)
    *   **Function:** `add_postgres_rls_policies()`
    *   **Database Engine Event Link:** `_install_rls_session_hook()` in [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py) listens to SQLAlchemy Session `after_begin` event and executes `SET LOCAL app.current_org_id = :oid` if context is hydrated.
*   **Target Tables & SQL Policies:**
    *   **Global Isolation Policy (`tenant_isolation`):**
        *   **Applied to:** `users`, `products`, `sales`, `discount_requests`, `expenses`, `invoices`, `accounts`, `journal_entries`, `bills`, `bank_accounts`, `bank_transactions`, `budgets`, `assets`, `documents`, `departments`, `employees`, `contracts`, `attendances`, `leave_types`, `leave_requests`, `payroll_runs`, `payslips`, `job_postings`, `applicants`, `appraisals`, `expense_claims`, `company_logos`, `staff_documents`, `letter_templates`, `claim_routings`, `report_runs`, `upload_sessions`
        *   **SQL Clause:** `USING (organization_id IS NOT NULL AND organization_id = app_current_org_id())`
    *   **Line-Level Policy (`tenant_isolation`):**
        *   **Applied to:** `invoice_lines`, `report_records`
        *   **SQL Clause:** `USING (EXISTS (SELECT 1 FROM parent_table WHERE parent_table.id = line.parent_id AND parent_table.organization_id = app_current_org_id()))`
    *   **Audit Policy (`tenant_isolation`):**
        *   **Applied to:** `audit_logs`
        *   **SQL Clause:** `USING ((organization_id IS NULL AND app_current_org_id() IS NULL) OR organization_id = app_current_org_id())`
    *   **Worker Bypass Policy (`worker_claim`):**
        *   **Applied to:** `background_jobs`
        *   **SQL Clause:** `USING (current_setting('app.worker_mode', true) = 'true' OR (organization_id IS NOT NULL AND organization_id = app_current_org_id()))`
    *   **Cross-Workspace Transfer Policy (`tenant_isolation`):**
        *   **Applied to:** `inventory_transfers`
        *   **SQL Clause:** `USING (from_organization_id = app_current_org_id() OR to_organization_id = app_current_org_id())`

---

## 5. Impersonation Mechanisms
*   **Platform Impersonation Action:**
    *   **File:** [backend/app/platform/services.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/services.py)
    *   **Class:** `PlatformImpersonationService`
    *   **Functions:**
        *   `start(tenant_id, platform_user_id, ip_address)`: Generates a tenant access token with the claim `"impersonation": True` and `"impersonation_read_only": True`.
        *   `end(platform_user_id, ip_address)`: Closes the impersonation session record.
*   **FastAPI Read-Only Enforcer Middleware:**
    *   **File:** [backend/app/middleware/impersonation.py](file:///E:/deskreen-master/zenith_v5/backend/app/middleware/impersonation.py)
    *   **Class:** `ImpersonationReadOnlyMiddleware(BaseHTTPMiddleware)`
    *   **Function:** `dispatch(request: Request, call_next)`
    *   **Action:** Decodes the JWT, checks if `impersonation_read_only` is true, and blocks all mutating HTTP verbs (`POST`, `PUT`, `PATCH`, `DELETE`) with HTTP 403.

---

## 6. Transfer-Token Ownership Rules
*   **Security Gating Rules:**
    *   **File:** [services/transfer_token_service.py](file:///E:/deskreen-master/zenith_v5/services/transfer_token_service.py)
    *   **Class:** `TransferTokenService`
    *   **Functions:**
        *   `validate_token(raw_token)`: Ensures the supplying organization is NOT equal to the requesting organization (`req.requesting_org_id == supplying_oid` raises ValueError).
        *   `validate_receive_token(raw_token)`: Verifies that the recipient is the original requestor of the token.
