# API Routing Technical Inventory

## 1. Middlewares
FastAPI middlewares are registered in [backend/app/main.py](file:///E:/deskreen-master/zenith_v5/backend/app/main.py):
*   **CORSMiddleware:** Handles browser CORS headers.
*   **TenantContextMiddleware:**
    *   **File:** [backend/app/middleware/tenant.py](file:///E:/deskreen-master/zenith_v5/backend/app/middleware/tenant.py)
    *   **Action:** Triggers cleanup of the Thread-local/Async `ContextVar` tenant ID context at the end of each request lifecycle.
*   **ImpersonationReadOnlyMiddleware:**
    *   **File:** [backend/app/middleware/impersonation.py](file:///E:/deskreen-master/zenith_v5/backend/app/middleware/impersonation.py)
    *   **Action:** Intercepts mutating requests (`POST`, `PUT`, `PATCH`, `DELETE`) by platform operators impersonating tenants, blocking them with HTTP 403.

---

## 2. Security & Dependency Injection
*   **Tenant Auth Resolver:**
    *   **Dependency:** `get_current_auth` in [backend/app/auth/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/dependencies.py)
    *   **Action:** Extracts HTTP Bearer JWT, validates it, and instantiates the request-scoped `AuthService` state machine.
*   **Module-Level Guard:**
    *   **Dependency:** `require_module(module_name: str)` in [backend/app/auth/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/dependencies.py)
    *   **Action:** Assures the authenticated user's role is granted access to the specific module per the `ROLE_ACCESS` matrix.
*   **Platform Auth Resolver:**
    *   **Dependency:** `get_current_platform_auth` in [backend/app/platform/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/dependencies.py)
    *   **Action:** Extracts and decodes platform operator JWT, confirming session validity against `platform_sessions`.

---

## 3. Router Packages & Routes Matrix
All tenant endpoint routers are under `backend/app/api/v1/` and mounted to FastAPI in [backend/app/api/v1/router.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/router.py).

### Authentication Router (`auth.py`)
*   `POST /api/v1/auth/login` (Login authentication)
*   `POST /api/v1/auth/logout` (Log out user session)
*   `POST /api/v1/auth/refresh` (Refresh JWT token)
*   `POST /api/v1/auth/forgot-password` (Forgot password token generation)
*   `POST /api/v1/auth/reset-password` (Reset password confirmation)
*   `GET /api/v1/auth/mfa/status` (MFA status check)
*   `POST /api/v1/auth/mfa/enroll` (Enroll MFA)
*   `POST /api/v1/auth/mfa/verify` (Verify MFA setup)
*   `POST /api/v1/auth/mfa/disable` (Disable MFA)

### Dashboard Router (`dashboard.py`)
*   `GET /api/v1/dashboard` (Loads core workspace stats: Sales, Low Stock, Expenses, Bills)

### CRM Router (`crm.py`)
*   `GET /api/v1/crm` (Load CRM Kanban dashboard state)
*   `POST /api/v1/crm/contacts` (Create new contact card)
*   `GET /api/v1/crm/contacts/{id}` (Get deep customer profile timelines)
*   `POST /api/v1/crm/opportunities` (Create opportunities)
*   `POST /api/v1/crm/activities` (Create customer activities logs)
*   `POST /api/v1/crm/presets` (Save preset filters)
*   `POST /api/v1/crm/variants` (Save Kanban view layout variants)
*   `GET /api/v1/crm/export` (Export CRM contacts/deals)

### Inventory Router (`inventory.py`)
*   `GET /api/v1/inventory` (Catalog search)
*   `POST /api/v1/inventory` (Add new product)
*   `PATCH /api/v1/inventory/{id}` (Update product details)
*   `DELETE /api/v1/inventory/{id}` (Remove product)
*   `POST /api/v1/inventory/transfers/token` (Issue a cryptographic transfer token)
*   `POST /api/v1/inventory/transfers/validate` (Validate received transfer token)
*   `POST /api/v1/inventory/transfers/request` (Save a token-based transfer request)

### Sales Router (`sales.py`)
*   `GET /api/v1/sales` (Query/Page sales history)
*   `POST /api/v1/sales` (Submit sale, post to ledger)
*   `GET /api/v1/sales/discount-requests` (Show pending approvals)
*   `POST /api/v1/sales/discount-requests/{id}/approve` (Approve price override)

### Invoices Router (`invoices.py`)
*   `POST /api/v1/invoices` (Draft invoice creation)
*   `GET /api/v1/invoices/{id}` (Retrieve invoice items)
*   `POST /api/v1/invoices/{id}/lines` (Add item line)
*   `DELETE /api/v1/invoices/{id}/lines/{line_id}` (Delete line)
*   `POST /api/v1/invoices/{id}/confirm` (Confirm invoice, decrement stock, post AR)
*   `POST /api/v1/invoices/{id}/payments` (Book payment, post cash entry)
*   `GET /api/v1/invoices/{id}/pdf` (Invoice PDF export)

### Accounts Router (`accounts.py`)
*   `GET /api/v1/accounts` (Chart of Accounts list)
*   `POST /api/v1/accounts` (Add account code)
*   `GET /api/v1/accounts/journals` (Query general ledger entries)
*   `POST /api/v1/accounts/journals` (Submit manual balanced journal split entry)
*   `GET /api/v1/accounts/trial-balance` (Trial Balance report)
*   `GET /api/v1/accounts/balance-sheet` (Balance Sheet statement)
*   `GET /api/v1/accounts/profit-loss` (P&L statement)

### HR & Payroll Router (`hr.py`)
*   `GET /api/v1/hr/employees` (Query staff active/inactive list)
*   `POST /api/v1/hr/employees` (Create employee card)
*   `POST /api/v1/hr/departments` (Add business department)
*   `POST /api/v1/hr/contracts` (Register salary contracts)
*   `POST /api/v1/hr/attendance` (Clock in/out records)
*   `POST /api/v1/hr/leaves` (Submit leave request)
*   `POST /api/v1/hr/payroll` (Compile payslip runs)

### Document Management Router (`documents.py`)
*   `GET /api/v1/documents` (Catalog list search)
*   `POST /api/v1/documents/upload` (Upload and register document attachments)

### Uploads & Storage Router (`uploads.py`)
*   `POST /api/v1/uploads/session` (Initialize chunked upload)
*   `POST /api/v1/uploads/chunk` (Upload binary chunk)

### Organizations Router (`organizations.py`)
*   `GET /api/v1/organizations/my` (Get active organization context metadata)

### Public Router (`public.py`)
*   `GET /menu/{org_id}/{table_slug}` (Public restaurant table menu view loading)
*   `POST /menu/{org_id}/{table_slug}/order` (Public customer order placement)
