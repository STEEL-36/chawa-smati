# Platform Remediation — Test Results

**Executed:** 2026-07-11

---

## Automated tests

**Command:**
```
python -m pytest tests/test_platform_control_plane.py -v --no-cov
```

**Result: 8 passed**

| Test | Result |
|------|--------|
| `test_platform_login_and_tenant_isolation` | PASS |
| `test_tenant_suspend_and_password_reset` | PASS |
| `test_impersonation_read_only_blocks_mutations` | PASS |
| `test_platform_audit_logged` | PASS |
| `test_platform_refresh_token` | PASS |
| `test_suspended_tenant_cannot_login` | PASS |
| `test_suspended_tenant_existing_token_unusable` | PASS |
| `test_platform_support_route` | PASS |

**Duration:** 172.87s

---

## Live HTTP verification (API `http://127.0.0.1:8000`)

| Check | Status | Detail |
|-------|--------|--------|
| Platform login | **200** | Tokens issued |
| Platform refresh | **200** | Body: `access_token`, `refresh_token` |
| `GET /platform/support` | **200** | `failed_logins` present |
| Suspend → tenant login | **401** | `"Your workspace is suspended or inactive..."` |
| Suspend → existing `/auth/me` | **401** | `"Workspace not found or inactive."` |

---

## Live frontend verification (Vite `http://127.0.0.1:5173`)

| Route | HTTP | SPA shell |
|-------|------|-----------|
| `/platform/login` | **200** | Yes (893 bytes HTML) |
| `/platform/dashboard` | **200** | Yes |
| `/platform/tenants` | **200** | Yes |
| `/platform/users` | **200** | Yes |
| `/platform/plans` | **200** | Yes |
| `/platform/billing` | **200** | Yes |
| `/platform/audit` | **200** | Yes |

All routes return the Vite React shell; client-side routing handles page components. API proxy configured to port 8000.

---

## Pre-remediation failures — status after fix

| Failure | After remediation |
|---------|-------------------|
| Refresh HTTP 500 | **200** — proven |
| Login succeeds when suspended | **401** — proven |
| `/auth/me` fails only after login | Login blocked **before** token issuance |
| Existing tokens usable | **401** on `/auth/me` and `/auth/refresh` |
| `GET /platform/support` 404 | **200** |
| Frontend pages unreachable | **200** on all 7 routes |
