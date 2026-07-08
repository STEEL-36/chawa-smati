# Scaling BizTrack — 5,000 Businesses / ~15,000 Users

This guide is based on **industry-standard multi-tenant SaaS architecture** (PostgreSQL shared-schema + `organization_id`, object storage, job queues, horizontal scaling) and a full audit of this codebase.

**Target load (example):**

| Metric | Value |
|--------|-------|
| Organizations (tenants) | ~5,000 |
| Users (~3 per business) | ~15,000 |
| Peak concurrent users | 200–500 (typical B2B SaaS) |
| Files per org | logos, PDFs, Excel/Word exports, staff documents |

---

## What breaks today (honest assessment)

| Layer | Current state | Limit |
|-------|---------------|-------|
| **App server** | Single `python main.py` Flet process | ~100–200 concurrent WebSocket sessions before latency spikes |
| **Database (dev)** | SQLite | **Not for production** — single writer, no real pooling |
| **Database (prod)** | PostgreSQL supported | Fine for 5k orgs **if** queries are paginated and pooled |
| **Connection pool** | Tuned via env (see below) | Default was ~15 connections — too low at peak |
| **File storage** | S3/MinIO + local dev fallback (`utils/storage.py`) | ✅ Direct upload API + quotas |
| **Heavy work** | PDF / Excel / Word generated **inline** in request | Blocks all users during large exports |
| **Queries** | Many `get_all()` full-table loads | Slow dashboards for mature businesses |
| **Rate limiting** | Nginx template now includes limits | Must be deployed on server |
| **Background jobs** | None | Month-end report storms hit everyone |

**Bottom line:** PostgreSQL can hold 5,000 tenants. The **application tier and file handling** must be upgraded before that load.

---

## Recommended architecture (production target)

```
                    ┌─────────────────────────────────────┐
  Internet ────────►│  CDN / WAF (Cloudflare, AWS WAF)    │
                    └─────────────────┬───────────────────┘
                                      │ HTTPS
                    ┌─────────────────▼───────────────────┐
                    │  Nginx (TLS, rate limits, 50MB body) │
                    └─────────────────┬───────────────────┘
                                      │
          ┌───────────────────────────┼───────────────────────────┐
          │                           │                           │
   ┌──────▼──────┐             ┌──────▼──────┐             (future)
   │  BizTrack   │             │  BizTrack   │             more replicas
   │  instance 1 │             │  instance 2 │             + sticky WS
   └──────┬──────┘             └──────┬──────┘
          │                           │
          └─────────────┬─────────────┘
                        │
          ┌─────────────▼─────────────┐
          │  PgBouncer (pool mode)    │  ← recommended at scale
          └─────────────┬─────────────┘
                        │
          ┌─────────────▼─────────────┐
          │  PostgreSQL 16            │
          │  shared schema + org_id   │
          │  (+ RLS optional)         │
          └───────────────────────────┘

          ┌───────────────────────────┐
          │  S3 / MinIO (object store)│  ← logos, PDFs, docs
          └───────────────────────────┘

          ┌───────────────────────────┐
          │  Redis + job worker       │  ← PDF/Excel/Word async
          │  (Celery / RQ / Dramatiq) │
          └───────────────────────────┘
```

### Why PostgreSQL (not SQLite) at 5k orgs

Industry consensus for B2B SaaS up to ~5,000–10,000 tenants:

- **Single database, shared tables**, every tenant row has `organization_id`
- **Composite indexes** `(organization_id, created_at)` on large tables
- **Row Level Security (RLS)** optional but recommended for defense-in-depth
- **PgBouncer** in front when many app connections are needed

SQLite is fine for **development only**. Production **must** set:

```bash
BIZTRACK_ENV=production
DATABASE_URL=postgresql+psycopg://user:pass@host:5432/biztrack
```

Use Docker: `.\scripts\start_product.ps1` or `docker compose up -d`.

---

## Phased rollout plan

### Phase 1 — Immediate (single server, low cost)

**Goal:** Support hundreds of concurrent users on one strong VPS.

| Action | Status |
|--------|--------|
| PostgreSQL in production (Docker Compose) | ✅ Ready |
| `init_db()` once per process (not per browser tab) | ✅ Done |
| Connection pool tuning (`DB_POOL_*` env vars) | ✅ Done |
| Nginx rate limits + 50MB upload + 600s export timeout | ✅ Template updated |
| systemd `ReadWritePaths` for invoices + account docs | ✅ Fixed |
| Disable public registration in prod | Set `BIZTRACK_ALLOW_PUBLIC_REGISTER=false` |
| Daily DB backup | `scripts/backup_postgres.sh` |
| Daily file backup | `scripts/backup_volumes.sh` |
| Server sizing | **8 vCPU, 16–32 GB RAM**, 200+ GB SSD |

**Environment (.env):**

```bash
BIZTRACK_ENV=production
DATABASE_URL=postgresql+psycopg://...
DB_POOL_SIZE=15
DB_MAX_OVERFLOW=25
DB_POOL_RECYCLE=1800
DB_POOL_PRE_PING=true
BIZTRACK_ALLOW_PUBLIC_REGISTER=false
```

### Phase 2 — Before 1,000 active businesses

| Action | Status |
|--------|--------|
| **Pagination** on sales, expenses, invoices, inventory lists | ✅ Done |
| **SQL aggregates** for dashboard (`SUM`, `COUNT` in DB) | ✅ Done |
| **Composite indexes** `(organization_id, created_at)` | ✅ Done |
| **PgBouncer** | ✅ In `docker-compose.yml` |
| **Move CRM/restaurant JSON** from `uploads/*.json` into PostgreSQL | ✅ `organizations.settings_json` + `utils/org_settings.py` |
| **File size limits** in app | ✅ `utils/file_limits.py` |
| **Monitoring** | ⚠️ Add on server (Grafana / cloud metrics) |

### Phase 3 — 1,000–5,000 businesses

| Action | Status |
|--------|--------|
| **Object storage (S3 / MinIO)** for logos, PDFs, uploads | ✅ `utils/storage.py` + MinIO in Compose |
| **Background job queue** for PDF, Excel, Word, large reports | ✅ `background_jobs` table + `worker.py` |
| **Redis** session/cache layer | ✅ `utils/cache.py` + Redis in Compose |
| **CDN** for static assets (`assets/`) | ⚠️ Configure at deploy |
| **Read replica** for reporting (optional) | ❌ Not yet |
| **Archival policy** | ❌ Not yet |

### Phase 4 — Enterprise / compliance tenants

| Action | When |
|--------|------|
| Dedicated database for one large customer | One tenant >20% of total load |
| HIPAA / data residency | Contract requires physical isolation |
| Hybrid tiering | Free/small on shared DB; enterprise on dedicated |

---

## File handling at scale

| Type | Current path | At 5k orgs | Recommendation |
|------|--------------|------------|----------------|
| Company logos | `uploads/logos/logo_org_{id}.*` | ~5k files | S3 + CDN |
| Invoice PDFs | `invoices/org_{id}/INV-*.pdf` | ~1M+ files | S3 + lifecycle rules |
| Staff documents | `uploads/staff_docs/` | Large | S3, virus scan |
| Excel/Word exports | Generated in memory, downloaded | CPU/RAM spikes | Async job + presigned URL |
| Branding JSON | `uploads/branding_org_{id}.json` | 5k files | Move to `organizations.settings` column |

**Backup rule:** Database backup **without** file volumes = broken PDF links and missing logos. Run **both**:

```bash
./scripts/backup_postgres.sh
./scripts/backup_volumes.sh
```

---

## Flet / WebSocket scaling notes

- Flet assigns **one isolated `page` per browser session** — good for multi-user.
- **One Python process** serves all sessions — bottleneck at high concurrency.
- Flet docs recommend **Uvicorn/Gunicorn** with `uvicorn.workers.UvicornWorker` for ASGI apps; BizTrack currently uses `ft.run()` directly.
- **WebSockets** require **sticky sessions** if you run multiple instances behind a load balancer.
- For 5k orgs, plan either:
  - **Vertical scale** (bigger server) + job queue for heavy work, **or**
  - **Split architecture**: keep Flet UI + add FastAPI REST for exports/uploads (longer-term).

References:

- [Flet deployment guide](https://flet.dev/docs/guides/python/deploying/)
- [Multi-tenant Postgres at scale](https://clickhouse.com/resources/engineering/multi-tenant-saas-postgres-architecture)

---

## Capacity planning (rough)

| Resource | Single-server target | Notes |
|----------|---------------------|-------|
| Concurrent users | 150–300 comfortable | With Phase 1 + pagination |
| PostgreSQL size | 50–200 GB | Depends on transaction volume |
| File storage | 500 GB – 2 TB | PDFs dominate |
| RAM | 16 GB minimum | ReportLab + openpyxl are memory-heavy |
| CPU | 8 vCPUs | PDF generation is CPU-bound |

**Peak events to plan for:** month-end reporting, bulk invoice PDF generation, morning login rush (bcrypt is CPU-heavy).

---

## Security at scale

- `BIZTRACK_ALLOW_PUBLIC_REGISTER=false` in production
- Nginx rate limits on login (see `deploy/nginx/biztrack.conf.example`)
- TLS via Let's Encrypt (Certbot)
- Firewall: only 80/443 public; PostgreSQL on private network
- Optional: Cloudflare WAF in front
- Per-tenant upload quotas — `utils/upload_quota.py` (default 5 GB/org via `DEFAULT_STORAGE_QUOTA_MB`; override per org in `settings_json.storage_quota_mb`)
- Direct-to-storage uploads — presigned PUT (S3/MinIO) or `/api/v1/uploads/direct/{token}` (local dev); browser bridge at `/api/v1/uploads/bridge/{token}`
- Virus scan — optional ClamAV (`VIRUS_SCAN_ENABLED`, `CLAMAV_HOST`); Docker profile `security`
- Image thumbnails — WebP thumbs via Pillow (`utils/image_processing.py`)
- Multipart resumable uploads — S3 multipart for files ≥ `UPLOAD_MULTIPART_THRESHOLD_MB` (default 100 MB)
- CDN — set `CDN_BASE_URL` for public asset URLs (logos, thumbs)

---

## Checklist before onboarding business #500

- [ ] Running on **PostgreSQL**, not SQLite
- [ ] `.env` production variables set
- [ ] Nginx reverse proxy with rate limits deployed
- [ ] Automated **DB + file** backups tested restore
- [ ] `scripts/preflight_prod.py` passes
- [ ] `scripts/health_check.py` in cron every 5 min
- [ ] Disk usage alerts (>80%)
- [ ] Public registration disabled unless intentional

## Checklist before business #5,000

- [ ] Pagination + SQL aggregates on all list views
- [ ] Object storage for files (enable `S3_ENDPOINT` + `CDN_BASE_URL` in production)
- [ ] Upload worker + optional ClamAV (`docker compose --profile security up`)
- [ ] Background jobs for PDF/Office exports
- [ ] PgBouncer or managed Postgres with connection pooling
- [ ] Monitoring dashboard (Grafana / cloud provider metrics)
- [ ] Load test: 300 simulated concurrent sessions

---

## Related docs

- [`START_PRODUCT.md`](START_PRODUCT.md) — one-command Docker production
- [`PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md) — deploy checklist
- [`PRODUCTION_RUNBOOK.md`](PRODUCTION_RUNBOOK.md) — operations
