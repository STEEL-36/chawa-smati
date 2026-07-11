# Deployment Guide

Quick path from git clone to production.

## 1. Prerequisites

- Docker + Docker Compose (recommended), or Python 3.12+ with PostgreSQL
- Domain with HTTPS (for production QR codes and PWA)
- Strong secrets (32+ random bytes)

## 2. Configure environment

```bash
cp .env.docker.example .env
```

Required before public exposure:

| Variable | Example |
|----------|---------|
| `POSTGRES_PASSWORD` | 32+ char random |
| `S3_SECRET_KEY` | 32+ char random |
| `ZENITH_QR_BASE_URL` | `https://app.yourcompany.com` |
| `BIZTRACK_ENV` | `production` |
| `BIZTRACK_ALLOW_PUBLIC_REGISTER` | `false` |
| `DOWNLOAD_SIGNING_SECRET` | random |
| `QR_SIGNING_SECRET` | random |

## 3. Deploy with Docker

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f app
```

## 4. Preflight (production)

```bash
export BIZTRACK_ENV=production
export DATABASE_URL=postgresql+psycopg://...
export POSTGRES_PASSWORD=...
python scripts/preflight_prod.py
```

## 5. Reverse proxy

Use [`deploy/nginx/biztrack.conf.example`](deploy/nginx/biztrack.conf.example) — TLS termination, rate limits, security headers.

## 6. Backups

```bash
DATABASE_URL=postgresql://... ./scripts/backup_postgres.sh
```

## 7. Health checks

- API: `http://127.0.0.1:8000/api/health` (or `http://localhost/api/health` via Docker frontend)
- Security: `python scripts/verify_security.py`
- Readiness score: `python scripts/score_readiness.py`

## Further reading

- [`docs/START_PRODUCT.md`](START_PRODUCT.md)
- [`docs/PRODUCTION_RUNBOOK.md`](PRODUCTION_RUNBOOK.md)
- [`docs/DEVSECOPS_CHECKLIST.md`](DEVSECOPS_CHECKLIST.md)
