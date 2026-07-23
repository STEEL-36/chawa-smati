# Production Hardening - Monitoring Plan

This plan details APM integrations, system resource metrics alerts, and automated backup testing to ensure site availability.

---

## 1. APM Integration & Alerts

* **Current Problem:** The platform relies on local console logs; there is no structured APM or alerting framework.
* **Business Risk:** Performance regressions, database locks, and security credential stuffing go unnoticed.
* **Priority:** **MEDIUM**
* **Required Change:** Integrate Sentry for application error tracking, and deploy Prometheus node-exporters to query CPU/Memory/DB connection pool metrics, displaying them in a Grafana dashboard.
* **Dependencies:** Prometheus, Grafana, Sentry account.
* **Expected Scalability Improvement:** Reduces recovery time (MTTR) from hours to minutes.
* **Target Milestone:** **Phase 2 (100-500 tenants)**

---

## 2. Automated Backup Validation (PITR)

* **Current Problem:** Database has daily backup scripts but lacks automated restore testing and WAL archiving validation.
* **Business Risk:** Corruption goes undetected, leading to massive data loss during database node failure.
* **Priority:** **HIGH**
* **Required Change:** Configure continuous WAL archiving using WAL-G or pgBackRest. Establish an automated daily cron job that downloads and restores backups on a secondary staging instance.
* **Dependencies:** pgBackRest.
* **Expected Scalability Improvement:** Gurarantees Zero Data Loss (RPO < 5 minutes).
* **Target Milestone:** **Phase 2 (100-500 tenants)**
