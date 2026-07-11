# Testing Report

**Updated:** 2026-07-10  
**Stack under test:** `E:\deskreen-master\zenith_v5` Docker compose → http://localhost:8088/

---

## 1. Automated results (this pass)

| Suite | Command | Result |
|-------|---------|--------|
| System validate | `docker compose exec backend python scripts/validate_system.py` | **7/7 PASS** |
| Security verify | `docker compose exec backend python scripts/verify_security.py` | **36/36 PASS** |
| Live API smoke | `python scripts/smoke_live_api.py --base http://localhost:8088` | **22/22 PASS** |
| Pytest (auth/workflows/modules/public) | `pytest tests/test_auth_api.py tests/test_workflows.py tests/test_modules_api.py tests/test_public_api.py -q` | **31 passed** |
| Frontend build + vitest | Docker `npm run build` + `vitest run` | **PASS** (4 unit tests) |
| Frontend HTTP | `GET /` | **200** |
| OpenAPI | `GET /api/docs` | **200** |

Seed admin (idempotent): `admin@example.com` / `AdminPass1!` via `scripts/seed_database.py`.

---

## 2. Live smoke coverage (W-map)

| ID | Journey | Result |
|----|---------|--------|
| W0 | Frontend + OpenAPI | Pass |
| W1 | Dashboard summary | Pass |
| W2 | Login + refresh + MFA status | Pass |
| W3 | `/me` + users list (tenant session) | Pass |
| W4 | Inventory create + sale + CRM store | Pass |
| W5 | Invoice create + line | Pass |
| W6 | Expense + claim submit | Pass |
| W7 | Accounts P&L | Pass |
| W8 | HR employee create | Pass |
| W9 | Documents mine + inbox | Pass |
| W10 | Restaurant route | Pass (200) |
| W11 | Manager approvals | Pass |
| W12 | Settings profile | Pass |
| W13 | Org isolation (pytest tenant suite) | Covered in security/pytest |

---

## 3. Security / tenancy smoke

| Check | Result |
|-------|--------|
| Registration gate in production | Pass |
| bcrypt-only passwords | Pass |
| Login rate limit | Pass |
| Upload validation / signed download | Pass |
| RBAC module guards | Pass |
| Cross-tenant password reset blocked | Pass |
| PostgreSQL RLS wiring | Pass |
| MFA enroll/verify | Pass |
| QR HMAC signing | Pass (after `QR_SIGNING_SECRET` wired) |

---

## 4. Docker Phase 8

| Service | Status |
|---------|--------|
| `db` (Postgres 16) | Healthy (`:5433`) |
| `redis` | Running (`:6380`) |
| `backend` | Running |
| `worker` | Running |
| `frontend` (nginx) | Running (`:8088`) |

Compose now injects `BIZTRACK_SECRET_KEY` + `QR_SIGNING_SECRET` (required for production QR signing).

---

## 5. How to re-run

```powershell
cd E:\deskreen-master\zenith_v5
docker compose up -d --build
docker compose exec -T backend python scripts/seed_database.py
docker compose exec -T backend python scripts/validate_system.py
docker compose exec -T backend python scripts/verify_security.py
python scripts/smoke_live_api.py --base http://localhost:8088
$env:BIZTRACK_ENV="development"
$env:DATABASE_URL="postgresql+psycopg://biztrack:localdev-postgres-password-min16@localhost:5433/biztrack"
python -m pytest tests/test_auth_api.py tests/test_workflows.py tests/test_modules_api.py tests/test_public_api.py -q
```

---

## 6. Remaining manual (optional)

- Tablet/phone photographic screenshot pack vs Flet `:8080`
- Full restaurant floor POS walkthrough with QR device
- Password-reset email delivery in a real SMTP environment
