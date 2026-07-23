# Authorization Technical Inventory

## 1. Tenant Roles
*   **Seeded Roles List:**
    *   **File:** [models/models.py](file:///E:/deskreen-master/zenith_v5/models/models.py)
    *   **Roles:** `admin`, `manager`, `accountant`, `sales`, `inventory`, `hr`, `restaurant_cashier`, `restaurant_waiter`, `restaurant_kitchen`
    *   **Labels Mapping:** `ROLE_LABELS` dict in [models/models.py](file:///E:/deskreen-master/zenith_v5/models/models.py)

---

## 2. Permissions & RBAC Mappings
*   **Module Access Permissions:**
    *   **File:** [models/models.py](file:///E:/deskreen-master/zenith_v5/models/models.py)
    *   **Mapping Matrix:** `ROLE_ACCESS` dictionary maps roles to accessible modules:
        *   `admin`: Full access to all 14 modules
        *   `manager`: Access to 12 modules (excludes settings)
        *   `accountant`: Access to `dashboard`, `expenses`, `invoices`, `accounts`, `documents`, `claims`
        *   `sales`: Access to `dashboard`, `sales`, `crm`, `invoices`, `documents`, `claims`, `restaurant`
        *   `inventory`: Access to `dashboard`, `inventory`, `documents`, `claims`, `restaurant`
        *   `hr`: Access to `dashboard`, `hr`, `documents`, `claims`
        *   `restaurant_cashier`: Access to `dashboard`, `restaurant`, `sales`, `documents`, `claims`
        *   `restaurant_waiter`: Access to `dashboard`, `restaurant`, `documents`, `claims`
        *   `restaurant_kitchen`: Access to `dashboard`, `restaurant`, `documents`, `claims`
*   **Server-Side Access Gating Helpers:**
    *   **File:** [utils/security.py](file:///E:/deskreen-master/zenith_v5/utils/security.py)
    *   **Functions:**
        *   `require_module_access(auth, module: str)`
        *   `require_any_module_access(auth, *modules: str)`
        *   `require_workspace_roles(auth, *roles: str)`
*   **FastAPI Routing Security Dependency:**
    *   **File:** [backend/app/auth/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/dependencies.py)
    *   **Function:** `require_module(module: str)` (Dependency wrapper that raises HTTP 403)
*   **Frontend Routing Access Gating:**
    *   **File:** [frontend/src/routes/ProtectedRoute.tsx](file:///E:/deskreen-master/zenith_v5/frontend/src/routes/ProtectedRoute.tsx)
    *   **Function:** `ProtectedRoute()` (Uses `canAccess` method from `useAuthStore`)

---

## 3. Platform Roles
*   **Platform Operators Roles:**
    *   **File:** [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py) (via `PLATFORM_ROLES` tuple and `PlatformUserRow`)
    *   **Roles:** `platform_owner`, `platform_support`, `platform_billing`
*   **Platform Operator Gating Helpers:**
    *   **File:** [backend/app/platform/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/dependencies.py)
    *   **Function:** `require_platform_roles(*roles: str)` (Raises HTTP 403 if operator does not match role)

---

## 4. Department Restrictions
*   **Staff and Attendance Gating:**
    *   **File:** [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   **Class:** `HRService`
    *   **Functions:**
        *   `get_employees()`: Scopes results to organization.
        *   `get_attendance_page()`: Filters records per organization.
*   **Report Generation Constraints:**
    *   **File:** [services/department_reports.py](file:///E:/deskreen-master/zenith_v5/services/department_reports.py)
    *   **Class:** `DepartmentReportService`
    *   **Functions:** Scopes ledger lines and salary payouts within specific departments.

---

## 5. Manager Approvals
*   **Discount Approval Workflows:**
    *   **File:** [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   **Class:** `SalesService`
    *   **Functions:**
        *   `create_discount_request(product_id, quantity, unit_price, original_price, discount_pct, created_by)`: Enqueues pending approval requests.
        *   `approve_discount(request_id, approved_by)`: Requires manager or admin roles to execute.
*   **Expense Limit Approvals:**
    *   **File:** [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   **Class:** `ExpenseService`
    *   **Functions:**
        *   `create_expense(category, amount, description, reference, created_by)`: Validates request against `ExpenseLimitService` thresholds.
        *   `approve_expense_claim(claim_id, approved_by)`: Gated behind manager/admin permission.
*   **Cross-Workspace Inventory Transfers Approval:**
    *   **File:** [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   **Class:** `InventoryService`
    *   **Functions:**
        *   `approve_inventory_transfer(transfer_id)`: Requires destination workspace manager or admin to deduct stock from source and add to destination.
