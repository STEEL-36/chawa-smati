# Background Jobs Technical Inventory

## 1. Database Model (Queues)
*   **Table:** `background_jobs`
    *   **File:** [database/db.py](file:///E:/deskreen-master/zenith_v5/database/db.py)
    *   **Class:** `JobRow`
    *   **Columns:** `id`, `organization_id`, `user_id` (FK `users.id`), `job_type` ("invoice_pdf", "report_export", "upload_process"), `status` ("pending", "running", "done", "failed"), `payload_json`, `result_json`, `error_message`, `created_at`, `started_at`, `completed_at`

---

## 2. Background Worker Runner
*   **Worker Process Script:** [worker.py](file:///E:/deskreen-master/zenith_v5/worker.py)
*   **Run command:** `python worker.py` (Starts background loop polling every `WORKER_POLL_SECONDS`, default 2 seconds).
*   **Handlers Mapping (`_HANDLERS`):**
    *   `invoice_pdf` -> `_run_invoice_pdf(payload: dict) -> dict`: Injects tenant context using `set_tenant_org_id(org_id)` and calls `InvoiceService.export_pdf(invoice_id)`.
    *   `upload_process` -> `_run_upload_process(payload: dict) -> dict`: Instantiates file processor, performs antivirus scanning, parses chunks, and saves to persistent storage bucket.

---

## 3. Job Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> pending : JobService.enqueue()
    pending --> running : JobService.claim_next()
    note right of pending
        PostgreSQL SELECT FOR UPDATE SKIP LOCKED
    end note
    
    state running {
        [*] --> HandlerExecution
    }
    
    running --> done : JobService.complete()
    running --> failed : JobService.fail()
```

---

## 4. PostgreSQL SKIP LOCKED Claiming Mechanics
*   **Service Class:** `JobService` in [services/job_service.py](file:///E:/deskreen-master/zenith_v5/services/job_service.py)
*   **Claiming Function:** `claim_next()`
*   **Mechanism details:**
    *   Checks database dialect: if dialect is `postgresql`, executes `SET LOCAL app.worker_mode = 'true'` (allows bypass of normal row-level security for job row updates).
    *   Runs SQL query equivalent to:
        ```sql
        SELECT * FROM background_jobs 
        WHERE status = 'pending' 
        ORDER BY created_at ASC 
        LIMIT 1 
        FOR UPDATE SKIP LOCKED;
        ```
    *   Sets status to `"running"` and updates `started_at` in a single database transaction.
    *   **Bypass Isolation Rule:** PostgreSQL row-level security policy `worker_claim` on the `background_jobs` table allows access to all rows if session parameter `app.worker_mode` is set to `'true'`. This allows worker threads to claim and process any tenant's enqueued background tasks.
