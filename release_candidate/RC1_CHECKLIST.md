# RC1 Checklist — Chawa Smati (BizTrack)

**Release candidate:** RC1  
**Date:** 2026-07-10  
**Stack:** FastAPI + React/MUI + PostgreSQL + Redis + Docker  
**App URL (local):** http://localhost:8088/

Scope for RC1: bug fixes, runtime/TypeScript/API errors, performance, security hardening, Docker and production validation. **No new features. No UI redesign. No architecture refactor.**

---

## 1. Build & type checks

| Check | Command / method | Result |
|-------|------------------|--------|
| Frontend `npm run build` (`tsc -b` + Vite) | Docker `Dockerfile.frontend` build stage | **PASS** |
| Frontend unit tests (Vitest) | `npm test` in image build | **PASS** (4 tests) |
| TypeScript project build | Included in `tsc -b && vite build` | **PASS** |
| Python tests | `python -m pytest tests -q` | **PASS** (52 passed, coverage ≥69%) |
| Docker image build (frontend) | `docker compose build frontend` | **PASS** |
| Docker image build (backend) | `docker compose build backend` | **PASS** |

---

## 2. Runtime / API validation

| Check | Result |
|-------|--------|
| `GET /api/health` | **200 OK** |
| Live smoke (`scripts/smoke_live_api.py`) | **22/22 PASS** |
| Alembic migrate on container start | **PASS** |
| Backend starts with production JWT gate | **PASS** (after weak-secret false-positive fix) |
| Frontend serves SPA + proxies `/api/` | **PASS** |

Smoke coverage includes: login/refresh, `/me`, MFA status, inventory, sale, expense, invoice+line, accounts P&L, HR employee, documents, claim, CRM, manager approvals, restaurant route, settings, users, dashboard.

---

## 3. Security hardening (RC1)

| Item | Status |
|------|--------|
| Fail-closed frontend `canAccess` | Done (prior gap closure) |
| Route-level module guards | Done |
| Production JWT strength check (entrypoint + settings) | **Done in RC1** |
| Preflight rejects weak `JWT_SECRET` / `POSTGRES_PASSWORD` | **Done in RC1** |
| `BIZTRACK_ALLOW_PUBLIC_REGISTER=false` recommended | Documented |
| Backend `require_module` on routers | Present |
| Security headers middleware | Present |
| Tenant context middleware | Present |

---

## 4. Docker validation

| Service | Expected | Observed |
|---------|----------|----------|
| `db` (Postgres 16) | healthy | healthy |
| `redis` | up | up |
| `backend` | up, migrations applied | up |
| `worker` | up | up |
| `frontend` (nginx) | up on `FRONTEND_PORT` (8088 local) | up |

Compose requires: `POSTGRES_PASSWORD`, `JWT_SECRET`, `S3_SECRET_KEY` (see `.env.docker.example`).

---

## 5. Production readiness gates

- [x] Feature-complete migration (verification ≥95%)
- [x] Automated tests green
- [x] Docker build + smoke green
- [x] Secrets not using documented placeholders in running env
- [ ] TLS / public HTTPS URL configured for real domain
- [ ] SMTP verified for password-reset delivery
- [ ] Off-host backup schedule verified (see `BACKUP_AND_ROLLBACK.md`)
- [ ] Staging soak / UAT sign-off by business owner

---

## 6. Sign-off

| Role | Name | Date | Signature |
|------|------|------|-----------|
| Engineering | | | |
| Security review | | | |
| Product / ops | | | |

**RC1 engineering status:** Ready for staging / limited production with conditions listed in `PRODUCTION_READINESS_REPORT.md`.
