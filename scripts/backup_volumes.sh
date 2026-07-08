#!/usr/bin/env bash
# Backup BizTrack file volumes (uploads, invoices, account_documents).
# Run alongside scripts/backup_postgres.sh — DB alone is not enough.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/biztrack}"
STAMP="$(date +%Y%m%d_%H%M%S)"
ARCHIVE="${BACKUP_DIR}/biztrack_files_${STAMP}.tar.gz"

mkdir -p "$BACKUP_DIR"

DIRS=()
for d in uploads invoices account_documents; do
  if [ -d "${ROOT}/${d}" ]; then
    DIRS+=("$d")
  fi
done

if [ ${#DIRS[@]} -eq 0 ]; then
  echo "[backup_volumes] No file directories found under ${ROOT}"
  exit 0
fi

echo "[backup_volumes] Archiving: ${DIRS[*]}"
tar -czf "$ARCHIVE" -C "$ROOT" "${DIRS[@]}"
echo "[backup_volumes] Wrote ${ARCHIVE} ($(du -h "$ARCHIVE" | cut -f1))"

# Keep last 14 daily archives (optional prune)
find "$BACKUP_DIR" -name 'biztrack_files_*.tar.gz' -mtime +14 -delete 2>/dev/null || true
