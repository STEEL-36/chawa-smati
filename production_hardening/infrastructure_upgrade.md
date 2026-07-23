# Production Hardening - Infrastructure Upgrade Roadmap

This roadmap outlines S3 storage integration, PgBouncer installation, and high-availability database/caching clusters setup.

---

## 1. Amazon S3 Storage Migration

* **Current Problem:** File uploads and PDF generation save files directly to local directories: `uploads/`.
* **Business Risk:** Restricts API nodes to single-instance servers, preventing horizontal scaling or multi-region deployments.
* **Priority:** **HIGH**
* **Required Change:** Rewrite file saving helper methods in the backend to stream upload files directly to an Amazon S3 (or compatible) bucket using `boto3`.
* **Dependencies:** AWS S3 config.
* **Expected Scalability Improvement:** Allows horizontal scaling across unlimited API container instances.
* **Target Milestone:** **Phase 3 (500-1000 tenants)**

---

## 2. pgBouncer Connection Pooling

* **Current Problem:** Application connects directly to PostgreSQL database with limited connection pooling capacity.
* **Business Risk:** Connections exhaust under load (>800 concurrent users), triggering API crashes.
* **Priority:** **HIGH**
* **Required Change:** Deploy pgBouncer in front of PostgreSQL, running in transaction pooling mode. Modify application config to connect via the pgBouncer port.
* **Dependencies:** pgBouncer docker image.
* **Expected Scalability Improvement:** Supports 10,000+ concurrent database connections with low memory footprint.
* **Target Milestone:** **Phase 2 (100-500 tenants)**

---

## 3. High Availability Caching (Redis Sentinel/Cluster)

* **Current Problem:** Application rate limits and state keys run on a single Redis instance.
* **Business Risk:** Single point of failure; cache server crash disables rate-limiters and breaks state dependencies.
* **Priority:** **MEDIUM**
* **Required Change:** Configure Redis in a master-replica setup managed by Redis Sentinel for auto-failovers.
* **Dependencies:** Sentinel configuration.
* **Expected Scalability Improvement:** Eliminates cache outage risks and allows cache sharding.
* **Target Milestone:** **Phase 3 (500-1000 tenants)**
