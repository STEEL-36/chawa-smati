# Deployment Guide — RC1 / Production

**Product:** Chawa Smati (BizTrack)  
**Stack:** Docker Compose — PostgreSQL, Redis, FastAPI backend, worker, React/nginx frontend (optional MinIO)

---

## 1. Prerequisites

- Docker Engine + Docker Compose v2  
- 2+ vCPU, 4+ GB RAM (8 GB recommended)  
- Domain + TLS certificates for public deploy  
- Strong secrets (do **not** use values from `.env.docker.example` as-is)

---

## 2. Configure environment

```bash
cd zenith_v5   # or your deploy path
cp .env.docker.example .env
```

Edit `.env` (minimum):

| Variable | Requirement |
|----------|-------------|
| `POSTGRES_PASSWORD` | ≥16 random chars; not `biztrack` / placeholders |
| `JWT_SECRET` | ≥32 random chars (`openssl rand -hex 32`) |
| `S3_SECRET_KEY` | Strong random (if MinIO/S3 enabled) |
| `FRONTEND_PORT` | e.g. `80` or `8088` for local |
| `PUBLIC_APP_URL` | Public HTTPS origin (QR + links) |
| `ZENITH_QR_BASE_URL` | Same HTTPS origin for restaurant QR |
| `CORS_ORIGINS` | Exact frontend origin(s), comma-separated |
| `BIZTRACK_ALLOW_PUBLIC_REGISTER` | `false` after initial admin setup |

Optional: copy additional knobs from `.env.example` (pool sizes, login lockout, upload limits, MFA).

**Preflight (recommended):**

```bash
export BIZTRACK_ENV=production
export DATABASE_URL=postgresql+psycopg://biztrack:$POSTGRES_PASSWORD@localhost:5433/biztrack
# export remaining secrets into the shell, then:
python scripts/preflight_prod.py
```

---

## 3. Build and start

```bash
docker compose up -d --build
```

Services: `db`, `redis`, `backend`, `worker`, `frontend` (+ `minio` if used).

Backend entrypoint:

1. Waits for PostgreSQL  
2. Refuses weak `JWT_SECRET` when `BIZTRACK_ENV=production`  
3. Runs Alembic + Postgres extras (indexes/RLS)  
4. Starts API on `:8000` (internal)

Frontend nginx proxies `/api/` → `backend:8000`.

---

## 4. Verify

```bash
curl -sS http://localhost:${FRONTEND_PORT:-80}/api/health
# expect: {"status":"ok","service":"chawa-smati-api"}

docker compose exec -T backend python scripts/smoke_live_api.py --base http://frontend
# expect: 22 checks, 0 failed
```

Open the UI; sign in with seeded or provisioned admin.

Default local demo (if seeded): `admin@example.com` / `AdminPass1!` — **change immediately** on any shared/staging/production host.

---

## 5. TLS (production)

Terminate HTTPS in front of the compose stack:

- Host nginx / Caddy / Traefik, or  
- AWS ALB / Cloud Load Balancer  

Use `deployment/nginx/production.conf.example` as a starting point. Set:

- `PUBLIC_APP_URL=https://app.yourdomain.com`  
- `ZENITH_QR_BASE_URL=https://app.yourdomain.com`  
- `CORS_ORIGINS=https://app.yourdomain.com`  

See also `deployment/aws/EC2_DEPLOYMENT.md` for EC2-oriented steps.

---

## 6. Migrations

Migrations run automatically on backend container start via `scripts/run_migrations.py`.

Manual (if needed):

```bash
docker compose exec backend python scripts/run_migrations.py
```

---

## 7. Worker

`worker` processes background jobs (PDF/exports) when `BIZTRACK_JOBS_ENABLED=true`. Keep it running in production.

---

## 8. Rollback

See `BACKUP_AND_ROLLBACK.md`. Quick path:

```bash
docker compose down
# restore DB dump + volumes
docker compose up -d
```

---

## 9. Operational checks after deploy

- [ ] Health endpoint 200  
- [ ] Login + refresh  
- [ ] Create sale / invoice smoke  
- [ ] Restaurant QR URL uses HTTPS (if restaurant)  
- [ ] Backups scheduled  
- [ ] Admin password rotated  
- [ ] Public registration disabled (unless intentional)
