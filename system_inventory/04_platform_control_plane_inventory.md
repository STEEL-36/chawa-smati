# Platform Control Plane Technical Inventory

## 1. Platform Operators & Users
*   **Table:** `platform_users`
    *   **File:** [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py)
    *   **Class:** `PlatformUserRow`
    *   **Service Layer Class:** `PlatformUserService` in [backend/app/platform/services.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/services.py)
*   **Operator Seeding:**
    *   **File:** [database/migrations.py](file:///E:/deskreen-master/zenith_v5/database/migrations.py)
    *   **Function:** `seed_org_defaults_session` and platform owner check utilizing env vars `PLATFORM_OWNER_EMAIL` and `PLATFORM_OWNER_PASSWORD`.

---

## 2. Platform Sessions
*   **Table:** `platform_sessions`
    *   **File:** [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py)
    *   **Class:** `PlatformSessionRow`
    *   **Active Session Management:** Hydrated via JWT and validated against database records by `get_current_platform_auth(credentials)` dependency in [backend/app/platform/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/dependencies.py).

---

## 3. Platform Audit Logs
*   **Table:** `platform_audit_logs`
    *   **File:** [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py)
    *   **Class:** `PlatformAuditLogRow`
    *   **Logging Service:** `PlatformAuditService` in [backend/app/platform/services.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/services.py)
    *   **Actions Tracked:** Operator login, logout, tenant suspension, plan updates, backup creation, and user deactivation.

---

## 4. Platform APIs & Routes
All operator routes are aggregated in [backend/app/platform/router.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/router.py).

### Authentication & Sessions
*   `POST /api/v1/platform/auth/login` (Platform operator login with MFA support)
*   `POST /api/v1/platform/auth/refresh` (Platform refresh token)
*   `POST /api/v1/platform/auth/logout` (Invalidates platform session JTI)
*   `GET /api/v1/platform/auth/me` (Operator metadata inquiry)
*   `POST /api/v1/platform/auth/reset-password` (Operator password update)

### Tenant Management
*   `GET /api/v1/platform/tenants` (Query/search all tenants)
*   `POST /api/v1/platform/tenants` (Create new tenant workspace)
*   `GET /api/v1/platform/tenants/{tenant_id}` (Tenant details)
*   `PATCH /api/v1/platform/tenants/{tenant_id}/status` (Change status)
*   `PATCH /api/v1/platform/tenants/{tenant_id}/plan` (Assign plan)
*   `PATCH /api/v1/platform/tenants/{tenant_id}/lock` (Lock/unlock tenant)
*   `POST /api/v1/platform/tenants/{tenant_id}/reset-admin-password` (Admin password override)
*   `GET /api/v1/platform/tenants/{tenant_id}/audit` (Retrieve tenant-specific audit trails)
*   `DELETE /api/v1/platform/tenants/{tenant_id}` (Cancel tenant account)

### User Management
*   `GET /api/v1/platform/users` (Query/search platform operator accounts)
*   `POST /api/v1/platform/users/{user_id}/enable` (Enable operator user)
*   `POST /api/v1/platform/users/{user_id}/deactivate` (Deactivate operator user)
*   `POST /api/v1/platform/users/{user_id}/reset-password` (Reset password)
*   `POST /api/v1/platform/users/{user_id}/force-logout` (Revoke all active sessions)
*   `GET /api/v1/platform/users/{user_id}/login-history` (Operator login history logs)

### Billing & Subscriptions
*   `GET /api/v1/platform/billing` (Billing Overview)
*   `GET /api/v1/platform/billing/summary` (Revenue aggregations summary)
*   `GET /api/v1/platform/subscriptions` (List subscription plans per tenant)
*   `POST /api/v1/platform/billing/payments` (Manual payment record booking)
*   `POST /api/v1/platform/billing/payments/{payment_id}/approve` (Approve pending payment)
*   `POST /api/v1/platform/billing/subscriptions/{subscription_id}/extend` (Extend subscription validity)
*   `POST /api/v1/platform/billing/credits` (Issue balance credit notes)

### Plan & Catalog Management
*   `GET /api/v1/platform/plans` (List all subscription plans)
*   `POST /api/v1/platform/plans` (Create new plan tier)
*   `PATCH /api/v1/platform/plans/{plan_id}` (Update plan quotas)
*   `DELETE /api/v1/platform/plans/{plan_id}` (Delete plan)
*   `GET /api/v1/platform/modules` (Get system module catalog)

### Support & Security
*   `GET /api/v1/platform/support` / `GET /api/v1/platform/support/overview` (Support queue overview)
*   `GET /api/v1/platform/support/audit-logs` (Support-scoped audit trail)
*   `GET /api/v1/platform/security` (Overview of login failures, MFA locks)
*   `POST /api/v1/platform/security/users/{platform_user_id}/revoke-sessions` (Operator session revocation)

### Impersonation & Backups
*   `POST /api/v1/platform/tenants/{tenant_id}/impersonate` (Initialize impersonation JWT)
*   `POST /api/v1/platform/impersonation/end` (Close impersonation logs)
*   `GET /api/v1/platform/impersonation` (List impersonation history logs)
*   `GET /api/v1/platform/backups` (List db dump metadata)
*   `POST /api/v1/platform/backups` (Trigger async db backup process)
*   `GET /api/v1/platform/system` (Query host CPU, disk, memory, connections)
