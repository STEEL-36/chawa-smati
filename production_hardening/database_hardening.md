# Production Hardening - Database Hardening Roadmap

This roadmap outlines database indexations, query routing, queue mitigations, and reporting optimizations to support multi-tenant scale.

---

## 1. Cumulative Ledger Recalculations (Historical Sums)

* **Current Problem:** P&L and Balance Sheet reports calculate balances dynamically by summing matching lines from genesis.
* **Business Risk:** Query timeouts and database lock queues as ledger transaction history grows to millions of rows.
* **Priority:** **HIGH**
* **Required Change:** Design monthly balance closing tables. Modify services to query static monthly closing balances and scan only lines in the current unclosed month.
* **Dependencies:** Database schema update.
* **Expected Scalability Improvement:** Fixed execution cost ($O(1)$ scaling regardless of historical transaction volume).
* **Target Milestone:** **Phase 3 (500-1000 tenants)**

---

## 2. Background Queue Polling Overhead

* **Current Problem:** Worker process polls the database table `background_jobs` using `SELECT FOR UPDATE SKIP LOCKED` every 2 seconds.
* **Business Risk:** Heavy database write IOPS and transaction locking on the primary node.
* **Priority:** **MEDIUM**
* **Required Change:** Migrate task management to Celery/Redis queue, eliminating database polling entirely.
* **Dependencies:** Celery, Redis.
* **Expected Scalability Improvement:** 100% reduction in worker DB connection load.
* **Target Milestone:** **Phase 2 (100-500 tenants)**

---

## 3. Read-Replica Query Routing

* **Current Problem:** All read queries (reports, lists, dashboards) execute on the primary PostgreSQL database instance.
* **Business Risk:** High CPU saturation on primary node, slowing checkouts during busy sales hours.
* **Priority:** **MEDIUM**
* **Required Change:** Configure read-replicas and update SQLAlchemy engine settings to route read-only operations to the read-replica host.
* **Dependencies:** PostgreSQL replication config.
* **Expected Scalability Improvement:** Offloads up to 70% of database query load from the primary write node.
* **Target Milestone:** **Phase 3 (500-1000 tenants)**

---

## 4. Concurrent Transfer Unique Constraint Crashes

* **Current Problem:** Checks for receiving products are non-atomic, leading to unique key conflicts.
* **Business Risk:** Failed checkouts and error crashes under concurrent inventory transfers.
* **Priority:** **HIGH**
* **Required Change:** Enclose product creation checks inside transaction blocks with try-except blocks catching IntegrityError to perform updates on conflict.
* **Dependencies:** None.
* **Expected Scalability Improvement:** 100% reduction in transactional concurrency crashes.
* **Target Milestone:** **Phase 1 (0-100 tenants)**
