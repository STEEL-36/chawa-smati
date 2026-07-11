# API Verification — Live Check

**Base URL:** `http://127.0.0.1:8765`  
**Auth:** Platform owner bearer token from live login  
**Executed:** 2026-07-11

---

## Auth endpoints

| Endpoint | Route exists | Auth | Status | Returns data | Notes |
|----------|--------------|------|--------|--------------|-------|
| `POST /api/v1/platform/auth/login` | **Yes** | Public | **200** | Yes — tokens + user | Proven |
| `POST /api/v1/platform/auth/logout` | **Yes** | Platform | **200** | Yes — `{message}` | Proven |
| `POST /api/v1/platform/auth/refresh` | **Yes** | Public | **500** | No | **Broken** — Internal Server Error with valid refresh token |
| `POST /api/v1/platform/auth/reset-password` | **Yes** | Public | **400** | Yes — error detail | Endpoint exists; invalid test token correctly rejected |

---

## Platform data endpoints

| Endpoint | Route exists | Auth | Status | Returns data | Notes |
|----------|--------------|------|--------|--------------|-------|
| `GET /api/v1/platform/dashboard` | **Yes** | Platform | **200** | Yes — tenants, users, storage, revenue, activity | Proven |
| `GET /api/v1/platform/tenants` | **Yes** | Platform | **200** | Yes — `{total, items}` (807 tenants) | Proven |
| `GET /api/v1/platform/users` | **Yes** | Platform | **200** | Yes — `{total, items}` | Proven |
| `GET /api/v1/platform/plans` | **Yes** | Platform | **200** | Yes — 3 plans | Proven |
| `GET /api/v1/platform/billing` | **Yes** | Platform | **200** | Yes — subscriptions + payments | Proven |
| `GET /api/v1/platform/support` | **No** | — | **404** | No | **Not wired** — route does not exist |
| `GET /api/v1/platform/support/overview` | **Yes** | Platform | **200** | Yes — `failed_logins` | Actual support endpoint |
| `GET /api/v1/platform/audit` | **Yes** | Platform | **200** | Yes — 22+ log entries | Proven |

---

## Token isolation (live)

| Test | Status | Expected |
|------|--------|----------|
| Platform token on `GET /api/v1/auth/me` | **401** | Rejected ✓ |
| Tenant token on `GET /api/v1/platform/dashboard` | **401** | Rejected ✓ |

---

## Broken endpoint detail

**`POST /api/v1/platform/auth/refresh`** with freshly issued valid `refresh_token`:
```
HTTP 500 Internal Server Error
```
Re-tested independently after fresh login — still 500.
