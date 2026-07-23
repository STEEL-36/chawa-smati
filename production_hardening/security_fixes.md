# Production Hardening - Security Fixes Roadmap

This roadmap outlines the prioritized security hardening items based on the Enterprise SaaS Scalability Audit.

---

## 1. JWT Session Revocation Blacklist

* **Current Problem:** JWT tokens are verified stateless-ly without querying a blacklist or active database sessions list.
* **Business Risk:** Compromised tokens or deactivated/demoted users continue to retain API access until token expiry.
* **Priority:** **HIGH**
* **Required Change:** Integrate Redis bloom filters or key-value lookups inside the JWT verification dependency `verify_token` in `backend/app/auth/jwt.py` to check for revoked token IDs (jti).
* **Dependencies:** Redis.
* **Expected Scalability Improvement:** Zero lag validation, immediate user access termination across all replicas.
* **Target Milestone:** **Phase 1 (0-100 tenants)**

---

## 2. API Abuse & Rate-Limit Alerting

* **Current Problem:** Rate limits drop excessive traffic, but the security log fails to trigger APM/monitoring alerts.
* **Business Risk:** Distributed scrapers or brute-force attempts continue unchecked, increasing infrastructure database CPU load.
* **Priority:** **MEDIUM**
* **Required Change:** Integrate Python's logging with Sentry or Prometheus metrics to trigger alerts on rate-limit breaches.
* **Dependencies:** APM integration.
* **Expected Scalability Improvement:** Real-time visibility into traffic anomalies.
* **Target Milestone:** **Phase 2 (100-500 tenants)**
