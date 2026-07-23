# Scalability Remediation Master Plan

This document outlines the priority-classified engineering roadmap to transition the Zenith ERP platform from its current architecture to enterprise scale (5,000 businesses, 50,000+ users, millions of transactions).

---

## 1. Capacity Projections

Below are the safe operational capacities modeled across each phase of remediation:

* **Current Architecture:**
  * Businesses: **50**
  * Users: **500**
  * Concurrent Users: **50**
  * Sales/Day: **1,000**
  * Inventory Movements/Day: **2,000**
* **After P0 (Must fix before production):**
  * Businesses: **150**
  * Users: **1,500**
  * Concurrent Users: **250**
  * Sales/Day: **10,000**
  * Inventory Movements/Day: **20,000**
* **After P1 (Must fix before 100 tenants):**
  * Businesses: **500**
  * Users: **5,000**
  * Concurrent Users: **1,000**
  * Sales/Day: **50,000**
  * Inventory Movements/Day: **100,000**
* **After P2 (Must fix before 1,000 tenants):**
  * Businesses: **1,500**
  * Users: **15,000**
  * Concurrent Users: **3,000**
  * Sales/Day: **150,000**
  * Inventory Movements/Day: **300,000**
* **After P3 (Must fix before 5,000 tenants):**
  * Businesses: **5,000**
  * Users: **50,000+**
  * Concurrent Users: **10,000+**
  * Sales/Day: **1,000,000+**
  * Inventory Movements/Day: **2,000,000+**

---

## 2. Priority Classifications & Roadmaps

---

### P0: Must Fix Before Production (Critical Security, Isolation & Data Integrity)

#### 1. In-Memory Rate Limiter Memory Leak (Heap DoS)
* **File:** [api/security_middleware.py L17-45](file:///E:/deskreen-master/zenith_v5/api/security_middleware.py#L17-45)
* **Estimated Effort:** 2 hours
* **Risk Level:** Low
* **Expected Gain:** Blocks memory exhaustion attacks from spoofed client IPs.
* **Remediation:** Cap the local IP dictionary size using an LRU cache or route rate limits through Redis.

#### 2. Disabled/Bypassed RLS on Token-Based Transfers
* **File:** [database/migrations.py L625-630](file:///E:/deskreen-master/zenith_v5/database/migrations.py#L625-630)
* **Estimated Effort:** 2 hours
* **Risk Level:** Low
* **Expected Gain:** Enforces database-level isolation policies on transfer records.
* **Remediation:** Alter transfer request tables to use `FORCE ROW LEVEL SECURITY` and create missing policies for child line-item tables.

#### 3. Double Commit Transaction Scope Split (Ledger Integrity)
* **File:** [services/services.py L2737-2769](file:///E:/deskreen-master/zenith_v5/services/services.py#L2737-2769)
* **Estimated Effort:** 2 hours
* **Risk Level:** Medium
* **Expected Gain:** Guarantees atomic writes for journal entry structures.
* **Remediation:** Remove the first commit. Execute `db.flush()` to populate the entry ID and commit once at the end of the transaction.

#### 4. CRM Disk-Based JSON File Storage
* **File:** [backend/app/api/v1/crm.py L85-100](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/crm.py#L85-100)
* **Estimated Effort:** 2 days
* **Risk Level:** High
* **Expected Gain:** Prevents lost updates and file locks.
* **Remediation:** Model CRM contacts, opportunities, and activities into relational database tables.

#### 5. Unlocked Inventory Decrements (Lost Updates)
* **Files:**
  * [services/services.py L1753-1760](file:///E:/deskreen-master/zenith_v5/services/services.py#L1753-1760) (`create_sale`)
  * [services/transfer_token_service.py L293-300](file:///E:/deskreen-master/zenith_v5/services/transfer_token_service.py#L293-300) (`dispatch_transfer`)
  * [services/transfer_token_service.py L395-401](file:///E:/deskreen-master/zenith_v5/services/transfer_token_service.py#L395-401) (`receive_transfer`)
* **Estimated Effort:** 3 hours
* **Risk Level:** Low
* **Expected Gain:** Blocks race conditions during concurrent checkouts and transfers.
* **Remediation:** Query the source products using SQLAlchemy `with_for_update()` to apply row-level database locks.

---

### P1: Must Fix Before 100 Tenants (Database Queries & Indexes)

#### 6. Missing Indexes on `journal_lines`
* **File:** [database/db.py L389-399](file:///E:/deskreen-master/zenith_v5/database/db.py#L389-399)
* **Estimated Effort:** 1 hour
* **Risk Level:** Low
* **Expected Gain:** Resolves full table scans on journal entry lists and balance calculations.
* **Remediation:** Add indexes on `entry_id` and `account_id` columns.

#### 7. Client-Side Python Summation in `get_account_balance`
* **File:** [services/services.py L2717-2726](file:///E:/deskreen-master/zenith_v5/services/services.py#L2717-2726)
* **Estimated Effort:** 2 hours
* **Risk Level:** Low
* **Expected Gain:** Reduces app memory usage by offloading summation to database engine.
* **Remediation:** Replace `.all()` and Python `sum()` with SQLAlchemy `func.sum()` aggregation query.

#### 8. Missing Indexes on `invoice_lines` and `sales`
* **File:** [database/db.py L340-349](file:///E:/deskreen-master/zenith_v5/database/db.py#L340-349), [L267-280](file:///E:/deskreen-master/zenith_v5/database/db.py#L267-280)
* **Estimated Effort:** 1 hour
* **Risk Level:** Low
* **Expected Gain:** Speeds up invoice line queries and POS dashboard reports.
* **Remediation:** Add indexes on `invoice_lines(invoice_id, product_id)` and `sales(product_id)`.

#### 9. FastAPI List Endpoints Lacking Pagination
* **Files:**
  * [backend/app/api/v1/accounts.py L120-122](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/accounts.py#L120-122) (journals)
  * [backend/app/api/v1/accounts.py L143-145](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/accounts.py#L143-145) (bills)
  * [backend/app/api/v1/inventory.py L54-62](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/inventory.py#L54-62) (search query)
* **Estimated Effort:** 4 hours
* **Risk Level:** Medium
* **Expected Gain:** Restricts payload sizes.
* **Remediation:** Bind standard limit/offset parameters to SQLAlchemy listings and update frontend fetch logic.

---

### P2: Must Fix Before 1,000 Tenants (Clustering & Infrastructure)

#### 10. Local Storage uploads/ Dependency
* **Files:** [backend/app/api/v1/crm.py L71](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/crm.py#L71) and all other local file writes.
* **Estimated Effort:** 1 day
* **Risk Level:** Medium
* **Expected Gain:** Enables backend horizontal container replication across nodes.
* **Remediation:** Migrate file uploads to S3-compatible cloud storage (AWS S3/MinIO) using Boto3.

#### 11. Database Queue Polling Overhead
* **File:** [services/job_service.py L47-72](file:///E:/deskreen-master/zenith_v5/services/job_service.py#L47-72)
* **Estimated Effort:** 3 days
* **Risk Level:** High
* **Expected Gain:** Eliminates database polling IOPS overhead and locks.
* **Remediation:** Transition database queue to Celery or Dramatiq using Redis broker.

#### 12. MFA & Rate Limiting Distributed Sync
* **Files:** [api/security_middleware.py L17](file:///E:/deskreen-master/zenith_v5/api/security_middleware.py#L17), [utils/cache.py](file:///E:/deskreen-master/zenith_v5/utils/cache.py)
* **Estimated Effort:** 4 hours
* **Risk Level:** Low
* **Expected Gain:** Synchronizes rate limits and auth states across multiple backend containers.
* **Remediation:** Route rate limit keys and transient MFA secrets exclusively through Redis.

#### 13. React DOM Table Rendering (Missing Virtualization)
* **File:** [frontend/src/components/DataTable.tsx L73-90](file:///E:/deskreen-master/zenith_v5/frontend/src/components/DataTable.tsx#L73-90)
* **Estimated Effort:** 1 day
* **Risk Level:** Medium
* **Expected Gain:** Retains fluid client interface rendering performance on lists with 10k+ entries.
* **Remediation:** Integrate `@tanstack/react-virtual` layout engine inside `DataTable`.

---

### P3: Must Fix Before 5,000 Tenants (High-Scale Optimization & Multi-Region)

#### 14. Real-Time Report Balance Compilation
* **File:** [services/services.py L3322-3375](file:///E:/deskreen-master/zenith_v5/services/services.py#L3322-3375)
* **Estimated Effort:** 3 days
* **Risk Level:** High
* **Expected Gain:** Restores sub-second P&L and Balance Sheet reports.
* **Remediation:** Create accounting period closing tables to store pre-aggregated historical balances.

#### 15. Single Database Instance Constraint
* **File:** [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py)
* **Estimated Effort:** 5 days
* **Risk Level:** High
* **Expected Gain:** Allows horizontal read scaling and geo-replicated deployments.
* **Remediation:** Configure pgBouncer connection pooling and PostgreSQL primary-replica configurations.

#### 16. Eager Route Imports (Frontend Bundle Bloat)
* **File:** [frontend/src/routes/index.tsx L1-44](file:///E:/deskreen-master/zenith_v5/frontend/src/routes/index.tsx#L1-44)
* **Estimated Effort:** 4 hours
* **Risk Level:** Low
* **Expected Gain:** Faster initial load times by downloading pages lazily.
* **Remediation:** Implement React Code-Splitting using `React.lazy` and `Suspense`.

#### 17. JWT Revocation Blacklist Gap
* **File:** [backend/app/auth/jwt.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/jwt.py)
* **Estimated Effort:** 3 hours
* **Risk Level:** Low
* **Expected Gain:** Instant session termination.
* **Remediation:** Implement JWT ID (JTI) claim validation backed by a Redis blocklist.

#### 18. Unpaginated HR Listings
* **File:** [backend/app/api/v1/hr.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/hr.py)
* **Estimated Effort:** 2 hours
* **Risk Level:** Low
* **Expected Gain:** Restricts large list sizes for employee logs.
* **Remediation:** Apply pagination limits to employee lists and attendance logs.

#### 19. Duplicate Checkouts (Idempotency Gaps)
* **File:** [backend/app/api/v1/sales.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/sales.py)
* **Estimated Effort:** 1 day
* **Risk Level:** Medium
* **Expected Gain:** Eliminates duplicate transactions caused by click retries.
* **Remediation:** Enforce idempotency middleware that checks unique request hashes in Redis.

#### 20. Queue Resource Allocation Starvation
* **File:** [worker.py](file:///E:/deskreen-master/zenith_v5/worker.py)
* **Estimated Effort:** 1 day
* **Risk Level:** Low
* **Expected Gain:** Isolates slow CPU tasks (PDF exports) from fast tasks (invoice generation).
* **Remediation:** Define Celery multi-queue configurations with fair-share limits per tenant.
