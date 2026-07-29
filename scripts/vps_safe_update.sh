#!/usr/bin/env bash
# Safe production update: pull code, backup PostgreSQL, rebuild app containers.
# Preserves user data — does NOT remove Docker volumes or recreate the database.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

BACKUP_DIR="${BACKUP_DIR:-/var/backups/biztrack}"
FRONTEND_PORT="${FRONTEND_PORT:-80}"
mkdir -p "$BACKUP_DIR"

if [[ ! -f .env ]]; then
  echo "ERROR: .env not found in $ROOT"
  exit 1
fi

TS="$(date +%Y%m%d_%H%M%S)"
DUMP="$BACKUP_DIR/biztrack_pre_update_${TS}.dump"

echo "==> [1/6] Backup PostgreSQL (custom format)"
docker compose exec -T db pg_dump -U biztrack -d biztrack -Fc --no-owner --no-privileges > "$DUMP"
echo "      Saved: $DUMP"

echo "==> [2/6] Pull latest code from GitHub"
git fetch origin
git checkout master
git pull --ff-only origin master

echo "==> [3/6] Rebuild application images (db/redis volumes untouched)"
docker compose build backend frontend worker

echo "==> [4/6] Rolling restart (PostgreSQL data volume is NOT recreated)"
docker compose up -d db redis
docker compose up -d backend worker frontend

echo "==> [5/6] Wait for API health"
for i in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${FRONTEND_PORT}/api/health" >/dev/null 2>&1; then
    echo "      Health OK"
    break
  fi
  if [[ "$i" -eq 30 ]]; then
    echo "ERROR: Health check failed after restart."
    echo "       Database backup is at: $DUMP"
    docker compose logs --tail=80 backend
    exit 1
  fi
  sleep 2
done

echo "==> [6/6] Optional smoke checks"
if docker compose exec -T backend python scripts/smoke_live_api.py --base "http://frontend" 2>/dev/null; then
  echo "      Smoke checks passed"
else
  echo "      Smoke checks skipped or failed — verify login manually."
fi

echo ""
echo "Update complete. User data preserved."
echo "Backup: $DUMP"
echo "Rollback: restore dump + redeploy previous git commit if needed (see release_candidate/BACKUP_AND_ROLLBACK.md)."
