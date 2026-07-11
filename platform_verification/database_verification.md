# Database Verification — Live Check

**Executed:** 2026-07-11  
**Runtime:** Local API `http://127.0.0.1:8765` (Docker **not running**)  
**Database file:** `zenith.db` (SQLite) — **not** `biztrack.db` (empty, 0 tables)  
**Method:** Direct SQLite inspection after live API exercise

---

## Summary

| Table | Exists? | Row count |
|-------|---------|-----------|
| `platform_users` | **Yes** | 1 |
| `platform_sessions` | **Yes** | 10 |
| `platform_audit_logs` | **Yes** | 21 |
| `plans` | **Yes** | 3 |
| `subscriptions` | **Yes** | 807 |
| `tenant_status` | **Yes** | 807 |
| `tenant_usage` | **Yes** | 807 |
| `tenant_billing_profiles` | **Yes** | 807 |
| `payments` | **Yes** | 0 |

All nine required tables **physically exist** in the active database.

---

## Per-table detail

### `platform_users`
- **Exists:** Yes
- **Row count:** 1
- **Foreign keys:** None
- **Used by APIs:** `POST /api/v1/platform/auth/login`, `GET /api/v1/platform/auth/me`, all platform-authenticated routes

### `platform_sessions`
- **Exists:** Yes
- **Row count:** 10 (grew during verification logins)
- **Foreign keys:** `platform_user_id` → `platform_users.id`
- **Used by APIs:** `POST /api/v1/platform/auth/login`, `logout`, `refresh` (session revocation check)

### `platform_audit_logs`
- **Exists:** Yes
- **Row count:** 21
- **Foreign keys:** `platform_user_id` → `platform_users.id`
- **Used by APIs:** `GET /api/v1/platform/audit`; written by login, suspend, password reset, impersonation

### `plans`
- **Exists:** Yes
- **Row count:** 3 (Starter, Professional, Enterprise)
- **Foreign keys:** None
- **Used by APIs:** `GET /api/v1/platform/plans`, `PATCH /api/v1/platform/tenants/{id}/plan`

### `subscriptions`
- **Exists:** Yes
- **Row count:** 807 (one per organization)
- **Foreign keys:** `plan_id` → `plans.id`, `organization_id` → `organizations.id`
- **Used by APIs:** `GET /api/v1/platform/billing`, `GET /api/v1/platform/subscriptions`, tenant detail

### `tenant_status`
- **Exists:** Yes
- **Row count:** 807
- **Foreign keys:** `organization_id` → `organizations.id`, `updated_by_platform_user_id` → `platform_users.id`
- **Used by APIs:** `GET /api/v1/platform/tenants`, `PATCH /api/v1/platform/tenants/{id}/status`

### `tenant_usage`
- **Exists:** Yes
- **Row count:** 807
- **Foreign keys:** `organization_id` → `organizations.id`
- **Used by APIs:** `GET /api/v1/platform/tenants`, `GET /api/v1/platform/dashboard`

### `tenant_billing_profiles`
- **Exists:** Yes
- **Row count:** 807
- **Foreign keys:** `organization_id` → `organizations.id`
- **Used by APIs:** `GET /api/v1/platform/billing`, tenant detail

### `payments`
- **Exists:** Yes
- **Row count:** 0 (no payment records created during verification)
- **Foreign keys:** `subscription_id` → `subscriptions.id`, `organization_id` → `organizations.id`, `approved_by_platform_user_id` → `platform_users.id`
- **Used by APIs:** `GET /api/v1/platform/billing`, `POST /api/v1/platform/billing/payments`, `POST .../approve`

---

## Environment note

Production Docker stack (`localhost:8088`, PostgreSQL on `5433`) was **not running** at verification time. Results reflect the **local dev SQLite** instance used by the live API on port **8765**.
