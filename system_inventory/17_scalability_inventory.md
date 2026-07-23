# System Performance & Scalability Technical Inventory

## 1. Database Connection Pools
Configured in [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py).
*   **SQLite WAL Engine configuration:**
    *   If database dialect is `sqlite`, listens to engine connection event and runs:
        ```sql
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        ```
    *   `connect_args` sets `check_same_thread: False` to allow multi-threaded access.
*   **PostgreSQL Production Pool Settings:**
    *   `pool_size` (default: `15`, configurable via env `DB_POOL_SIZE`): Size of the persistent connection pool.
    *   `max_overflow` (default: `25`, configurable via env `DB_MAX_OVERFLOW`): Max connections allowed to overflow pool size.
    *   `pool_recycle` (default: `1800` seconds, configurable via env `DB_POOL_RECYCLE`): Connection lifetime recycle duration.
    *   `pool_pre_ping` (default: `True`, configurable via env `DB_POOL_PRE_PING`): Confirms connection health before executing.
    *   `pool_timeout` (default: `30` seconds, configurable via env `DB_POOL_TIMEOUT`): Wait timeout for pool slots.

---

## 2. Indexes Optimization
Performance indices are created during database setup via `ensure_performance_indexes()` in [database/migrations.py](file:///E:/deskreen-master/zenith_v5/database/migrations.py):
*   `ix_users_email` (unique index on `users.email`).
*   `ix_platform_sessions_user` (composite index on `platform_sessions(platform_user_id, created_at)`).
*   `ix_payments_org_created` (composite index on `payments(organization_id, created_at)`).
*   `ix_audit_logs_org_created` (composite index on `audit_logs(organization_id, created_at)`).
*   Foreign key indices (e.g. `organization_id` on tenant tables) are built automatically by PostgreSQL constraints.

---

## 3. API Pagination
Handled via pagination utilities in [utils/pagination.py](file:///E:/deskreen-master/zenith_v5/utils/pagination.py):
*   **Defaults:** `DEFAULT_PAGE_SIZE = 50`, `MAX_PAGE_SIZE = 200`.
*   **Helpers:**
    *   `clamp_page(page)`: Ensures requested page is `>= 1`.
    *   `clamp_page_size(page_size)`: Restricts page size to max `200` to prevent memory overflows.
    *   `Page(Generic[T])`: Container class wrapping list items, total record count, page number, and page size, exposing helper properties `total_pages`, `has_prev`, and `has_next`.
*   **Usage:** Applied across list routes (e.g., `/api/v1/sales`, `/api/v1/invoices`, `/api/v1/inventory`).

---

## 4. Redis & In-Memory Caching
Implemented in [utils/cache.py](file:///E:/deskreen-master/zenith_v5/utils/cache.py):
*   **Redis Check:** `redis_enabled()` looks for env var `REDIS_URL`.
*   **Implementation:** If `REDIS_URL` is configured, utilizes `redis.from_url()` with string decoding enabled.
*   **Functions:**
    *   `cache_get(key)`: Fetches JSON payloads from Redis.
    *   `cache_set(key, value, ttl)`: Caches JSON strings.
    *   `cache_delete(key)`: Revokes keys.
*   **Thread-Safe In-Memory Fallback:** If Redis is down/disabled, utilizes a local Python dictionary `_local_cache: dict[str, tuple[str, float]]` protected by a threading `Lock` to handle session and rate-limit counters.

---

## 5. Worker Concurrency Architecture
*   **PostgreSQL SKIP LOCKED Pattern:** Background jobs claimed by [worker.py](file:///E:/deskreen-master/zenith_v5/worker.py) use Postgres `SELECT ... FOR UPDATE SKIP LOCKED` concurrency, allowing multiple worker threads/processes to scale horizontally and claim pending tasks from the `background_jobs` table without race conditions or locks contention.
