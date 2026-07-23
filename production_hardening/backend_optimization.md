# Production Hardening - Backend Optimization Roadmap

This roadmap outlines API idempotency implementations, unpaginated HR endpoint mitigations, and backend transactional flow hardening.

---

## 1. API Idempotency Keys

* **Current Problem:** Mutating API endpoints (such as checkouts or journal entries) lack idempotency validations.
* **Business Risk:** Retries or double-clicks generate duplicate payments, duplicate sales, and out-of-balance entries.
* **Priority:** **HIGH**
* **Required Change:** Add middleware to extract an `X-Idempotency-Key` header, check for existence in Redis cache, return cached response if matched, or lock key during execution.
* **Dependencies:** Redis.
* **Expected Scalability Improvement:** 100% protection against concurrent duplicate transaction submissions.
* **Target Milestone:** **Phase 1 (0-100 tenants)**

---

## 2. Unpaginated HR Employees & Attendance Lists

* **Current Problem:** `/api/v1/hr/employees` and `/api/v1/hr/attendance` return complete history logs in a single payload.
* **Business Risk:** High memory consumption on API nodes and long request-response latency as workforce size grows.
* **Priority:** **MEDIUM**
* **Required Change:** Add optional `page` and `page_size` query params. Update services to restrict queries and return Page dataclass schemas.
* **Dependencies:** None.
* **Expected Scalability Improvement:** Fast payload generation; payload limits bounded to $O(1)$ size.
* **Target Milestone:** **Phase 2 (100-500 tenants)**
