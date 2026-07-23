# Production Hardening - Final Implementation Roadmap

This document serves as the prioritized engineering plan organizing the security, database, frontend, backend, infrastructure, and monitoring hardening tasks into milestones to support scaling from 50 to 5,000 tenants.

---

## 1. Hardening Phases Overview

```mermaid
gantt
    title Production Hardening Roadmap
    dateFormat  X
    axisFormat %d
    section Phase 1 (0-100 Tenants)
    JWT Blacklist           :active, p1_1, 0, 10
    Idempotency Keys        :active, p1_2, 0, 10
    Unique Constraint Fix   :active, p1_3, 0, 10
    section Phase 2 (100-500 Tenants)
    DOM Table Virtualization: p2_1, 10, 20
    pgBouncer Integration   : p2_2, 10, 20
    Job Queue Celery        : p2_3, 10, 20
    APM and Alerting        : p2_4, 10, 20
    HR API Pagination       : p2_5, 10, 20
    section Phase 3 (500-1000 Tenants)
    S3 Uploads Migration    : p3_1, 20, 35
    Ledger Monthly Closings : p3_2, 20, 35
    Kubernetes Migration    : p3_3, 20, 35
    Redis Sentinel          : p3_4, 20, 35
    Read Replica Routing    : p3_5, 20, 35
    section Phase 4 (1000-5000 Tenants)
    Canary Deployments      : p4_1, 35, 50
    Multi-Region Cluster    : p4_2, 35, 50
```

---

## 2. Hardening Milestones

### Phase 1: 0-100 tenants
* **Focus:** Data integrity, checkouts protection, session controls.
1. **JWT Blacklist:** Verify and prevent demoted users from calling API nodes ([security_fixes.md](file:///E:/deskreen-master/zenith_v5/production_hardening/security_fixes.md)).
2. **API Idempotency:** Deploy `X-Idempotency-Key` checking middleware on sales and journal endpoints to block duplicate submissions ([backend_optimization.md](file:///E:/deskreen-master/zenith_v5/production_hardening/backend_optimization.md)).
3. **Product Transfer Concurrency Fix:** Harden receiving branch product inserts to catch unique constraint conflicts ([database_hardening.md](file:///E:/deskreen-master/zenith_v5/production_hardening/database_hardening.md)).

### Phase 2: 100-500 tenants
* **Focus:** Resource optimization, dashboard speed, basic observability.
1. **DOM Virtualization:** Integrate TanStack Virtual inside `DataTable.tsx` to virtualize table rows ([frontend_optimization.md](file:///E:/deskreen-master/zenith_v5/production_hardening/frontend_optimization.md)).
2. **pgBouncer:** Set up pgBouncer in front of PostgreSQL to prevent connection starvation ([infrastructure_upgrade.md](file:///E:/deskreen-master/zenith_v5/production_hardening/infrastructure_upgrade.md)).
3. **Worker queue to Celery:** Offload background tasks to Celery/Redis workers to eliminate database queue polling ([database_hardening.md](file:///E:/deskreen-master/zenith_v5/production_hardening/database_hardening.md)).
4. **Sentry & Prometheus:** Deploy APM tools to monitor exceptions and connection levels ([monitoring_plan.md](file:///E:/deskreen-master/zenith_v5/production_hardening/monitoring_plan.md)).
5. **HR APIs Pagination:** Add limits to attendance and employee endpoints ([backend_optimization.md](file:///E:/deskreen-master/zenith_v5/production_hardening/backend_optimization.md)).

### Phase 3: 500-1000 tenants
* **Focus:** Horizontal scaling, database replication, ledger summarization.
1. **S3 Migration:** Relocate uploads out of the local disk directory to Amazon S3 bucket storage ([infrastructure_upgrade.md](file:///E:/deskreen-master/zenith_v5/production_hardening/infrastructure_upgrade.md)).
2. **Ledger Monthly Closings:** Build monthly balance closing summaries to avoid genesis sum calculations ([database_hardening.md](file:///E:/deskreen-master/zenith_v5/production_hardening/database_hardening.md)).
3. **EKS Migration:** Move backend services to Kubernetes clusters with autoscaling enabled ([deployment_strategy.md](file:///E:/deskreen-master/zenith_v5/production_hardening/deployment_strategy.md)).
4. **Read Replicas:** Route analytical and reporting requests to replica servers ([database_hardening.md](file:///E:/deskreen-master/zenith_v5/production_hardening/database_hardening.md)).

### Phase 4: 1000-5000 tenants
* **Focus:** High availability, multi-region routing.
1. **Canary Releases:** Set up zero-downtime canary updates using ArgoCD ([deployment_strategy.md](file:///E:/deskreen-master/zenith_v5/production_hardening/deployment_strategy.md)).
2. **Multi-Region Databases:** Deploy globally replicated PostgreSQL instances to decrease latencies across multiple regions.
