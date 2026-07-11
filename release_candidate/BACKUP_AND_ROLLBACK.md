# Backup and Rollback — RC1

**Product:** Chawa Smati (BizTrack)  
**Date:** 2026-07-10

Data lives in: PostgreSQL volume (`pgdata`), file volumes (`uploads`, `invoices`), optional MinIO (`minio_data`). **Database dump alone is not a full backup.**

---

## 1. What to back up

| Asset | Compose volume / path | Script |
|-------|----------------------|--------|
| PostgreSQL | `pgdata` | `scripts/backup_postgres.sh` |
| Uploads / invoices / account docs | named volumes or bind mounts | `scripts/backup_volumes.sh` |
| MinIO objects | `minio_data` | `docker run` + `mc mirror` or volume tar |
| `.env` secrets | host file (never in git) | secure copy / vault |

---

## 2. PostgreSQL backup (custom format)

From a host with `pg_dump` and network access to Postgres:

```bash
export DATABASE_URL="postgresql://biztrack:YOUR_PASSWORD@127.0.0.1:5433/biztrack"
export BACKUP_DIR=/var/backups/biztrack
./scripts/backup_postgres.sh
# → $BACKUP_DIR/biztrack_YYYYMMDD_HHMMSS.dump
```

Via Docker (example):

```bash
docker compose exec -T db pg_dump -U biztrack -d biztrack -Fc --no-owner --no-privileges \
  > "/var/backups/biztrack/biztrack_$(date +%Y%m%d_%H%M%S).dump"
```

**Retention:** keep ≥14 daily dumps; test restore monthly.

---

## 3. File volume backup

```bash
export BACKUP_DIR=/var/backups/biztrack
./scripts/backup_volumes.sh
# → biztrack_files_YYYYMMDD_HHMMSS.tar.gz
```

For Docker named volumes, also:

```bash
docker run --rm -v zenith_v5_uploads:/data -v /var/backups/biztrack:/backup alpine \
  tar czf /backup/uploads_$(date +%Y%m%d).tar.gz -C /data .
# repeat for invoices / minio_data as needed
```

---

## 4. Restore PostgreSQL

1. Stop writers:

```bash
docker compose stop backend worker frontend
```

2. Restore dump (destroys current DB contents for that database):

```bash
# drop/recreate or restore into empty DB
docker compose exec -T db pg_restore -U biztrack -d biztrack --clean --if-exists \
  < /path/to/biztrack_YYYYMMDD_HHMMSS.dump
```

Or from host file piped into `pg_restore` via `docker compose exec -T`.

3. Start stack:

```bash
docker compose up -d
docker compose exec backend python scripts/run_migrations.py  # if needed
```

4. Verify: `/api/health`, login, spot-check critical records.

---

## 5. Restore file volumes

```bash
docker compose stop backend worker
tar xzf /var/backups/biztrack/biztrack_files_TIMESTAMP.tar.gz -C /path/to/restore
# or docker volume restore via alpine tar extract into named volume
docker compose up -d
```

---

## 6. Application rollback (image / code)

1. Note current image IDs: `docker compose images`  
2. Check out previous known-good git tag / commit  
3. `docker compose up -d --build`  
4. If schema moved forward incompatibly, restore DB from dump taken **before** the bad deploy  

**Rule:** never roll forward schema without a pre-deploy dump.

---

## 7. Emergency procedure

| Step | Action |
|------|--------|
| 1 | `docker compose stop frontend backend worker` |
| 2 | Preserve failing logs: `docker compose logs > /tmp/incident.log` |
| 3 | Restore last known-good DB dump + file archives |
| 4 | Redeploy last known-good images/tag |
| 5 | Smoke: health + login + one write path |
| 6 | Post-incident: rotate JWT if tokens may have leaked |

---

## 8. RC1 validation note

Backup scripts are present and documented. **Scheduled off-host backup execution must be confirmed by ops before calling production “fully ready.”** See `KNOWN_ISSUES.md` and `PRODUCTION_READINESS_REPORT.md`.
