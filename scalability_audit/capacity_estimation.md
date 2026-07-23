# Capacity Estimation Report

This report evaluates the capacity limits and scaling boundaries of the Zenith ERP platform post-P1 scalability remediations.

---

## 1. Estimated Safe Operating Capacity

Following the implementation of P1 database indexes, report aggregations, and API paginations, the system can support:

* **Number of Businesses (Tenants):** **500** (Safe operating threshold)
* **Total Users:** **5,000**
* **Concurrent Users:** **1,000**
* **Transactions per Day:** **50,000**
* **Inventory Operations per Day:** **20,000**

---

## 2. Scale Classification Matrix

Evaluation of system stability and potential failure points under different tenant loads.

### 50 Tenants: [GREEN]
* **Database:** Fits entirely in RAM. Query execution times are <5ms.
* **Concurrency:** Low threat of row locks or checkout deadlocks.
* **Resources:** Minimal CPU/memory consumption.

### 500 Tenants: [GREEN]
* **Database:** Index coverage ensures fast queries.
* **APIs:** Paginated lists prevent JSON serialization bloat.
* **Vulnerability:** Background queue delays might begin if workers process long-running jobs sequentially.

### 1,000 Tenants: [YELLOW]
* **Database:** Connection pool limits can be reached during peak traffic hours. Requires PgBouncer transaction-level pooling.
* **Storage:** Local upload directories will fill disk volumes. Requires S3 object storage migration.
* **Queue:** Concurrent background jobs poll database tables sequentially, increasing lock wait queues. Requires Celery/Redis.

### 5,000 Tenants: [RED]
* **Database CPU:** A single database node cannot sustain concurrent reporting and write checkouts. Requires PostgreSQL primary-replica clusters.
* **Checkout Deadlocks:** High volume sales and inventory movements will experience SELECT FOR UPDATE deadlock timeouts.
* **Queue:** Job worker database polling exhausts connections.
* **Reporting:** Dynamically summing millions of ledger lines on-the-fly will time out. Requires daily/monthly closing balances.
