# Background Jobs Audit

This audit evaluates the system's background processing model (`worker.py` and `services/job_service.py`) and its suitability for peak workload processing under scale.

---

## 1. Current Queue Architecture & Limitations

* **Implementation:** Custom PostgreSQL database-backed task queue.
* **Evidence:** [services/job_service.py L47-72](file:///E:/deskreen-master/zenith_v5/services/job_service.py#L47-72) and [worker.py L79-87](file:///E:/deskreen-master/zenith_v5/worker.py#L79-87).
* **Vulnerabilities:**
  1. **High Database Write IOPS:** Multiple worker processes querying `background_jobs` every 2 seconds (`poll = float(os.getenv("WORKER_POLL_SECONDS", "2"))`) will consume significant database connections and increase write overhead.
  2. **Head-of-Line Blocking:** There is only a single logical queue. If a tenant submits an export job that takes 10 minutes to run, it will block invoice PDF generation jobs for all other tenants.
  3. **No Per-Tenant Rate Limiting:** An enterprise tenant uploading a bulk CSV containing thousands of records will enqueue hundreds of jobs, causing resource starvation for other tenants.
  4. **Poor Error Handling:** If a job fails, the system marks it as `failed` immediately. There is no automatic retry mechanism, exponential backoff, or dead-letter queue (DLQ) support.

---

## 2. Peak Load Safety Assessment

* **Verdict: UNSAFE.** Under enterprise peak loads (100,000+ daily sales, millions of journal entries), the background worker queue will fail.
* **Why:** The CPU-bound nature of PDF generation combined with database connection pool limits will cause worker processes to block. This increases API timeouts and results in database deadlock contention on the `background_jobs` table.

---

## 3. Core Recommendations

1. **Migrate to Celery / Redis Queue:** Replace the custom PostgreSQL job queue with **Celery** or **Dramatiq** using **Redis** as a transport broker. This offloads queue overhead from the primary PostgreSQL database to memory.
2. **Establish Queue Isolation (Multi-Queue Setup):** Create separate queues:
   * `high_priority` (for fast operations like invoice PDF generation).
   * `default` (for normal reports).
   * `bulk_exports` (for slow, CPU/IO-heavy operations).
3. **Implement Per-Tenant Fair Share Scheduling:** Bound the maximum number of concurrent workers allocated to a single tenant to prevent one tenant from monopolizing resources.
4. **Implement Automatic Retry with Exponential Backoff:** For transient network/database errors.
