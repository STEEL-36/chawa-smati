# Chawa Smati — Production Quick Start

Multi-tenant ERP: **FastAPI + React + PostgreSQL**. Flet reference UI preserved at `ui/`, `main.py`.

## 1. Install dependencies

```bash
cd zenith_v5
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/macOS

pip install -r requirements.txt -r backend/requirements.txt -r requirements-dev.txt
cd frontend && npm install && cd ..
```

## 2. Configure environment

```bash
copy .env.example .env          # Windows
# cp .env.example .env          # Linux/macOS
```

Minimum for local dev:

```env
DATABASE_URL=sqlite:///zenith.db
JWT_SECRET=change-me-local-dev-secret-min-32-chars
CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
```

For PostgreSQL production:

```env
BIZTRACK_ENV=production
DATABASE_URL=postgresql+psycopg://biztrack:PASSWORD@localhost:5432/biztrack
JWT_SECRET=strong-random-secret-min-32-chars
POSTGRES_PASSWORD=strong-db-password
```

## 3. Run database migrations

```bash
python scripts/run_migrations.py
```

Optional seed (first admin workspace):

```bash
python scripts/seed_database.py
# Default: admin@example.com / AdminPass1!
```

## 4. Start backend

```bash
python -m backend.run
# API docs: http://127.0.0.1:8000/api/docs
```

## 5. Start frontend

```bash
cd frontend && npm run dev
# UI: http://127.0.0.1:5173
```

## 6. Test

```bash
python -m pytest tests/ -q
python scripts/verify_security.py
python scripts/validate_system.py
cd frontend && npm test
```

## Docker (production)

```bash
copy .env.docker.example .env
# Set POSTGRES_PASSWORD, JWT_SECRET, S3_SECRET_KEY
docker compose up -d --build
# UI: http://localhost  |  API: http://localhost/api/docs
```

## Flet reference (unchanged)

```bash
pip install -r requirements-legacy.txt
python main.py   # http://127.0.0.1:8080
```

## Documentation

- [`migration/final_report.md`](migration/final_report.md)
- [`migration/migration_status.md`](migration/migration_status.md)
- [`deployment/aws/EC2_DEPLOYMENT.md`](deployment/aws/EC2_DEPLOYMENT.md)
