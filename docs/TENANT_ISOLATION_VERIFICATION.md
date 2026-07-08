# Multi-Tenant Isolation Verification Report

**Application:** Chawa Smati (`zenith_v5`)  
**Model:** Shared database, `organization_id` per tenant row  
**Date:** 2026-07-08

---

## 1. Application layer

| Control | Implementation | Verified |
|---------|----------------|----------|
| Service queries scoped by org | `_org_id(auth)` on all tenant services | Yes — automated grep + code review |
| Module RBAC | `@guarded_service(module)` on all module services | Yes — `verify_security.py` |
| Cross-workspace password reset | Membership check before reset | Yes — `check_password_reset_idor` |
| Upload sessions | Server-side org/user only; no public create | Yes — `check_upload_api_hardened` |
| Public file access | HMAC signed URLs only | Yes — `check_signed_download_roundtrip` |

## 2. Database layer (PostgreSQL production)

| Control | Tables |
|---------|--------|
| RLS `tenant_isolation` policy | All `TENANT_TABLES`, `upload_sessions`, `background_jobs`, `audit_logs` |
| Cross-org inventory transfers | `inventory_transfers` — policy on `from_organization_id` OR `to_organization_id` |
| Report data | `report_runs`, `report_records` (via join to run org) |
| Invoice lines | Subquery policy via parent `invoices.organization_id` |
| Worker jobs | `app.worker_mode = 'true'` bypass for claim only |

**SQLite dev:** RLS not enforced — acceptable for local dev only. Production **must** use PostgreSQL.

## 3. Tenant context

- `set_tenant_org_id()` / `get_tenant_org_id()` in `database/tenant_context.py`
- SQLAlchemy `after_begin` hook sets `SET LOCAL app.current_org_id` on PostgreSQL

## 4. Automated tests

```bash
python scripts/verify_security.py          # includes module_guard, IDOR, RLS wiring
pytest tests/test_security_tenant.py       # cross-tenant service isolation
pytest tests/test_security_rbac.py         # role/module gates
```

## 5. Manual verification (staging)

1. Log in as Org A admin — note invoice/expense IDs
2. Log in as Org B admin — attempt to access Org A IDs via UI/API
3. Expect: "not found" or permission errors, never foreign tenant data
4. Attempt forged upload session / unsigned download URL — rejected
5. Attempt unsigned restaurant QR in production — rejected

## 6. Residual risks

| Risk | Mitigation |
|------|------------|
| Missing org filter on new table | Add to `TENANT_TABLES` + RLS in `ensure_postgres_rls()` |
| Branch/school IDs | Not in current schema — org-level only |
| Read replica lag | Use primary for auth writes |

## 7. Sign-off checklist

- [ ] PostgreSQL with RLS enabled in production
- [ ] `verify_security.py` passing in CI
- [ ] Tenant isolation pytest suite passing
- [ ] Manual cross-tenant test on staging completed
