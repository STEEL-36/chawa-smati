# Platform Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** Platform operator suspends a tenant (`POST /api/v1/platform/tenants/{tenant_id}/status` with status `"suspended"`).
*   **Suspension Execution:**
    *   Updates `TenantStatusRow.status` to `"suspended"`.
    *   Sets `OrganizationRow.is_active` to `False`.
    *   Updates `SubscriptionRow.status` to `"suspended"`.
*   **API Gating and Session Revocation Side Effects:**
    *   **Login Blocked:** Future user logins checking memberships in `_apply_session_from_memberships()` fail with a `ValueError` indicating the workspace is suspended.
    *   **Existing Sessions Revoked:** Active API tokens calling `get_current_auth` resolve to `hydrate_auth()`, which queries the database and raises `ValueError("Workspace not found or inactive.")` if `org.is_active` is False, returning `HTTP 401 Unauthorized` and blocking all ongoing sessions immediately.
*   **Database Tables Affected:**
    *   `organizations`
    *   `tenant_status`
    *   `subscriptions`
    *   `platform_audit_logs`
*   **Services Called:**
    *   `PlatformTenantService` in [backend/app/platform/services.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/services.py)
*   **Journals Posted:** None.
*   **Inventory Movements:** None.
*   **CRM Updates:** None.
*   **Dashboard Updates:** None.
*   **Reports Affected:** Operator audit trails.

---

## 2. Integration Status & Analysis

### Connected Modules
*   **Platform Status → Authentication:** Setting `org.is_active = False` blocks new logins and revokes existing sessions.

### Missing Connections
*   **Platform Status → Background Workers (Worker Bypass):** Suspending a tenant does not cancel running or enqueued background tasks in the `background_jobs` table for that tenant. Because background workers claim tasks using a bypass RLS policy, the worker continues to run background PDF renders and file processing tasks for suspended tenants.

### Partial Connections
*   **Active Session Termination:** Handled globally at the API dependency layer (`hydrate_auth`), which checks workspace status on every request.

### Unused Tables
*   None.

### Unused Services
*   None.

### Orphaned Data Paths
*   **Orphaned Background Tasks:** In-progress file uploads or background PDF rendering tasks enqueued before suspension will still be executed by the worker.
