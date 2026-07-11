#!/usr/bin/env bash
# Start Chawa Smati as a working product (PostgreSQL + FastAPI + React).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PORT="${FRONTEND_PORT:-80}"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required. Install Docker Engine or Docker Desktop."
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "Docker daemon is not running. Start Docker, then retry."
  exit 1
fi

if [[ ! -f .env ]]; then
  cp .env.docker.example .env
  echo "Created .env from .env.docker.example — edit POSTGRES_PASSWORD and JWT_SECRET before public deploy."
fi

IMPORT_SQLITE="${IMPORT_SQLITE:-0}"
if [[ "${1:-}" == "--import-sqlite" ]] || [[ "$IMPORT_SQLITE" == "1" ]]; then
  if [[ -f zenith.db ]]; then
    cat > docker-compose.override.yml <<'YAML'
services:
  backend:
    environment:
      SQLITE_URL: sqlite:////import/zenith.db
    volumes:
      - ./zenith.db:/import/zenith.db:ro
    command: ["python", "deploy/docker/entrypoint.py"]
YAML
    echo "Will import zenith.db into PostgreSQL on first start."
  else
    echo "zenith.db not found; skipping import."
  fi
fi

export FRONTEND_PORT="$PORT"
echo "Building and starting Chawa Smati product stack..."
docker compose up -d --build

echo ""
echo "Chawa Smati product is starting."
echo "  Local UI:  http://127.0.0.1:${PORT}/"
echo "  Health:    python scripts/health_check.py http://127.0.0.1:${PORT}/api/health"
echo "  Logs:      docker compose logs -f backend frontend"
