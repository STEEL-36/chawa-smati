# Phase B — Security Regression Report

**Date:** 2026-07-10  
**Scope:** Re-run auth, RBAC, MFA, JWT, session, upload, audit, and tenant security suites after Phase B hardening

---

## Verdict: **PASS**

Full suite: **67 passed**, coverage **69.62%** (≥ 69% gate).

---

## Suites executed

| Suite | File | Focus | Result |
|-------|------|-------|--------|
| Auth / JWT | `tests/test_auth_api.py` | Login, refresh, logout, password reset | **PASS** |
| MFA | `tests/test_security_mfa.py` | Enroll + TOTP required when enabled | **PASS** |
| RBAC | `tests/test_security_rbac.py` | Sales role denied inventory / discount approve / user create | **PASS** |
| Workflows RBAC | `tests/test_security_workflows.py` | Sales cannot approve leave/claims | **PASS** |
| Session | `tests/test_security_session.py` | Idle session expiry | **PASS** |
| Tenant (legacy) | `tests/test_security_tenant.py` | Cross-org expense delete | **PASS** |
| Audit | `tests/test_security_audit.py` | Audit immutability / IP | **PASS** |
| Upload | `tests/test_security_upload.py` | MIME / upload checks | **PASS** |
| Phase B tenant+rollback | `tests/test_phase_b_reliability.py` | New isolation + compensating GL | **PASS** |
| Phase A integrity | `tests/test_phase_a_integrity.py` | Sale GL / stock / invoice AR | **PASS** |
| Workflows | `tests/test_workflows.py` | Module smoke (sales now seeded with CoA) | **PASS** |

Command:

```text
python -m pytest tests/ -q
→ 67 passed, coverage 69.62%
```

---

## Fixture hardening (test-only)

`tests/conftest.py` `seed_admin()` now calls `seed_org_defaults_session` so workflow/API sales always have chart-of-accounts codes required by fail-closed GL. **No production auth/RBAC logic changed.**

---

## Scenario matrix (security)

| ID | Scenario | Result |
|----|----------|--------|
| SEC-1 | JWT login / refresh / logout | **PASS** |
| SEC-2 | MFA enroll + challenge | **PASS** |
| SEC-3 | RBAC module denials | **PASS** |
| SEC-4 | Session idle expiry | **PASS** |
| SEC-5 | Tenant expense isolation | **PASS** |
| SEC-6 | Audit / upload guards | **PASS** |
| SEC-7 | Coverage gate ≥ 69% | **PASS** (69.62%) |
