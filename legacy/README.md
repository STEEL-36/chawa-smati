# Legacy Flet UI (archived)

This folder contains the **deprecated** Flet desktop/web UI. It is **not used** in production.

## Stack (legacy only)

```bash
pip install -r requirements-legacy.txt
cd legacy
python main.py   # http://127.0.0.1:8080
```

Or: `docker compose -f docker-compose.legacy.yml up`

## Production stack

Use FastAPI + React instead:

```bash
python -m backend.run
cd frontend && npm run dev
# or: docker compose up -d --build
```
