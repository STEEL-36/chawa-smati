# BizTrack — Working Product (not demo)

Use **Docker Compose** to run BizTrack with **PostgreSQL**, persistent uploads, and production mode.

## One command (Windows)

```powershell
cd zenith_v5
.\scripts\start_product.ps1
```

Import your existing `zenith.db` data on first start:

```powershell
.\scripts\start_product.ps1 -ImportSqlite
```

Open: **http://localhost:8080/**

## One command (Linux / server)

```bash
cd zenith_v5
cp .env.docker.example .env
# edit .env — set POSTGRES_PASSWORD and ZENITH_QR_BASE_URL
docker compose up -d --build
```

## What this gives you

| Demo (before) | Product (now) |
|---------------|---------------|
| SQLite file on your PC | PostgreSQL with persistent volume |
| `python main.py` dev server | Production `BIZTRACK_ENV=production` |
| Data lost if file deleted | `pgdata` Docker volume survives restarts |
| No health checks | DB healthcheck + `scripts/health_check.py` |
| Open registration always | Configurable via `.env` |

## After first login

1. Create your admin account at `/` → **Get a Free Trial**
2. Complete onboarding
3. Lock registration in `.env`:
   ```
   BIZTRACK_ALLOW_PUBLIC_REGISTER=false
   ```
4. Restart: `docker compose up -d`

## Public internet deploy

1. Deploy this same stack on a Linux VPS
2. Point domain to server
3. Put Nginx + HTTPS in front (see `docs/PRODUCTION_RUNBOOK.md`)
4. Set `ZENITH_QR_BASE_URL=https://yourdomain.com`

## Commands

```bash
docker compose logs -f app      # live logs
docker compose ps               # status
docker compose down             # stop
python scripts/health_check.py http://localhost:8080/
```

## Backup PostgreSQL

```bash
docker compose exec db pg_dump -U biztrack -Fc biztrack > backup.dump
```
