# Production Readiness — BizTrack

**Current status: Ready for staged production** (PostgreSQL + HTTPS + Linux server).  
**Not ready for:** unattended public launch without completing the checklist below.

**Fastest path to a working product (not SQLite demo):** see [`docs/START_PRODUCT.md`](START_PRODUCT.md) — one command with Docker Compose (`scripts/start_product.ps1` or `scripts/start_product.sh`).

---

## Readiness scorecard

| Area | Status | Notes |
|------|--------|-------|
| Application code | ✅ | Compiles; `scripts/validate_system.py` passes |
| Dev database (SQLite) | ✅ | `zenith.db` — 40 tables |
| Production database guard | ✅ | Refuses SQLite when `BIZTRACK_ENV=production` |
| PostgreSQL migration tool | ✅ | `utils/migrate_sqlite_to_postgres.py` |
| Deploy templates | ✅ | `deploy/nginx/`, `deploy/systemd/` |
| Backup / restore scripts | ✅ | `scripts/backup_postgres.sh`, `restore_postgres.sh` |
| Preflight checks | ✅ | `scripts/preflight_prod.py` |
| Health monitoring | ✅ | `scripts/health_check.py` |
| Mobile / PWA | ✅ | Responsive UI, `assets/icon.png`, build scripts |
| HTTPS / reverse proxy | ⚠️ | Templates exist — you must configure on server |
| Docker product stack | ✅ | `docker-compose.yml` + `scripts/start_product.ps1` |
| PostgreSQL hosting | ⚠️ | Included in Docker stack; configure password in `.env` |
| Secrets management | ⚠️ | Use `.env` on server (see `.env.example`) |
| Debug instrumentation | ✅ | Removed from `main.py` / `settings_view.py` |
| Automated tests | ✅ | `tests/test_api_e2e.py` (API integration) |
| CI/CD pipeline | ❌ | Not configured |
| Rate limiting / WAF | ⚠️ | Nginx template includes limits — deploy on server |
| Scaling guide (5k orgs) | ✅ | [`docs/SCALING.md`](SCALING.md) |
| Security guide + hardening | ✅ | [`docs/SECURITY.md`](SECURITY.md) |
| Centralized logging | ❌ | Add (e.g. journald + Loki, or cloud logs) |

---

## Production architecture

```
Internet → Nginx (443, TLS) → React frontend (127.0.0.1:80)
                                      ↓ /api/
                              FastAPI backend (127.0.0.1:8000)
                                      ↓
                              PostgreSQL (private network)
```

The React app is served as static files; `/api/` is proxied to FastAPI. Nginx terminates TLS on the public host.

---

## Pre-deploy checklist

### 1. Server

- [ ] Ubuntu 22.04+ or similar Linux VPS
- [ ] Python 3.10+ venv with `pip install -r requirements.txt`
- [ ] Firewall: allow **80**, **443**; block **5432** from public internet
- [ ] Domain DNS A record → server IP

### 2. PostgreSQL

- [ ] Create database `biztrack` and dedicated user
- [ ] Set `DATABASE_URL` (see `.env.example`)
- [ ] Migrate data from SQLite if needed:

```bash
python utils/migrate_sqlite_to_postgres.py \
  --sqlite sqlite:///zenith.db \
  --postgres "$DATABASE_URL"
```

### 3. Environment variables

Copy `.env.example` → `.env` on the server:

| Variable | Required | Purpose |
|----------|----------|---------|
| `BIZTRACK_ENV` | Yes | Must be `production` |
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `JWT_SECRET` | Yes | API authentication |
| `PUBLIC_APP_URL` | Yes* | HTTPS public URL for links and QR ordering |
| `ZENITH_QR_BASE_URL` | Yes* | Same as public app URL if using Docker frontend |
| `BIZTRACK_ALLOW_PUBLIC_REGISTER` | Recommended | Set `false` to disable open signups |
| `API_PORT` | Optional | Default 8000 (backend); UI on port 80 via Docker |

### 4. Preflight

```bash
export $(grep -v '^#' .env | xargs)
python scripts/preflight_prod.py
```

Expected: `[READY] Preflight passed.`

### 5. Systemd + Nginx

Follow `docs/PRODUCTION_RUNBOOK.md`:

1. `deploy/systemd/biztrack.service.example` → `/etc/systemd/system/biztrack.service`
2. `deploy/nginx/biztrack.conf.example` → Nginx site config
3. `certbot --nginx` for HTTPS
4. `systemctl enable --now biztrack`

### 6. Backups

```bash
chmod +x scripts/backup_postgres.sh scripts/restore_postgres.sh
# Cron example — daily 2am:
# 0 2 * * * cd /path/to/zenith_v5 && DATABASE_URL=... ./scripts/backup_postgres.sh
```

### 7. Monitoring

```bash
# Manual health check
python scripts/health_check.py https://app.yourcompany.com/

# Cron / uptime monitor every 5 min
python scripts/health_check.py http://127.0.0.1:8000/api/health
```

### 8. Smoke test after deploy

- [ ] Landing page loads over HTTPS
- [ ] Register disabled if `BIZTRACK_ALLOW_PUBLIC_REGISTER=false`
- [ ] Admin can sign in
- [ ] Dashboard, Sales, Inventory modules load
- [ ] Mobile: bottom nav + quick actions work
- [ ] Restaurant QR opens correct HTTPS URL
- [ ] File upload (logo / documents) works
- [ ] Backup + restore tested on staging DB

---

## Local validation (dev)

```powershell
cd zenith_v5
python scripts\validate_system.py
python scripts\health_check.py http://127.0.0.1:8000/api/health
```

---

## Known gaps before enterprise scale

1. **Limited automated tests** — expand beyond `tests/test_api_e2e.py`
2. **Single backend instance** — scale vertically first; add load balancer + multiple API replicas for high traffic
3. **Session storage** — in-memory; multi-instance deploy needs sticky sessions or shared session store
4. **Offline mode** — not implemented (KiliMax-style offline requires sync architecture)
5. **Email / SMS** — not wired for password reset notifications

---

## Quick reference

| Task | Command |
|------|---------|
| Dev validation | `python scripts/validate_system.py` |
| Production preflight | `BIZTRACK_ENV=production DATABASE_URL=... python scripts/preflight_prod.py` |
| Health check | `python scripts/health_check.py <url>` |
| Backup | `DATABASE_URL=... ./scripts/backup_postgres.sh` |
| Mobile network dev | `.\scripts\run_mobile_network.ps1` |
| PWA build | `.\scripts\build_mobile.ps1 web` |

See also: `docs/PRODUCTION_RUNBOOK.md`, `docs/MOBILE_TABLET_DEPLOYMENT.md`
