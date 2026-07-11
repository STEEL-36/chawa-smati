# Migration Progress Checklist

| # | Module | Audit | Models | API | React UI | Integrated | Verified |
|---|--------|-------|--------|-----|----------|------------|----------|
| 0 | Auth & Onboarding | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 1 | Organizations | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 2 | Dashboard | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 3 | Inventory | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 4 | Sales | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 5 | Expenses | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 6 | Invoices | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 7 | Accounts | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 8 | CRM | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 9 | HR | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 10 | Documents | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 11 | Claims | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 12 | Users | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 13 | Settings | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 14 | Manager Ops | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 15 | Restaurant | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 16 | Public QR | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |
| 17 | Reporting | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 18 | Landing | ✅ | — | — | ✅ | ✅ | 🟡 |
| 19 | Uploads | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 |

**Legend:** ✅ Done · 🟡 Needs live-stack verification · ⬜ Pending

## Flet cutover

**Flet is deprecated.** Production and development use FastAPI + React only.

- `docker compose up` → React + API (no Flet)
- `pip install -r requirements.txt` → no Flet dependency
- Legacy Flet: `pip install -r requirements-legacy.txt` + `python main.py` or `docker-compose.legacy.yml`

## E2E tests
```bash
python -m pytest tests/test_api_e2e.py -v
```

## Run the full stack
```bash
docker compose -f docker-compose.saas.yml up --build
```
