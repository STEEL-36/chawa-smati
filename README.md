# Chawa Smati (BizTrack)

Multi-tenant business ERP — inventory, sales, finance, HR, invoicing, and restaurant ordering. Built with **Python**, **Flet**, and **SQLAlchemy**.

## Quick start (local)

```bash
cd zenith_v5
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
python main.py
```

Open **http://127.0.0.1:8080/** and register a workspace admin.

## Configuration

Copy the environment template — **never commit a real `.env` file**:

```bash
copy .env.example .env        # Windows
# cp .env.example .env        # macOS/Linux
```

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | PostgreSQL in production; omit for SQLite dev (`zenith.db`) |
| `BIZTRACK_ENV` | Set `production` for prod hardening |
| `DOWNLOAD_SIGNING_SECRET` | HMAC for private file downloads (required in prod) |
| `QR_SIGNING_SECRET` | Signed restaurant table QR links |
| `ZENITH_QR_BASE_URL` | Public HTTPS URL for QR codes |

See [`.env.example`](.env.example) for the full list.

## Production (Docker)

```bash
copy .env.docker.example .env
# Edit POSTGRES_PASSWORD, S3_SECRET_KEY, ZENITH_QR_BASE_URL
docker compose up -d --build
```

Docs: [`docs/START_PRODUCT.md`](docs/START_PRODUCT.md), [`docs/PRODUCTION_RUNBOOK.md`](docs/PRODUCTION_RUNBOOK.md).

## Security

```bash
python scripts/verify_security.py
pytest tests/ -q
```

- [`docs/SECURITY.md`](docs/SECURITY.md)
- [`docs/SECURITY_AUDIT_REPORT.md`](docs/SECURITY_AUDIT_REPORT.md)
- [`docs/GITHUB_READINESS_REPORT.md`](docs/GITHUB_READINESS_REPORT.md)

## Database

| Environment | Engine | Default |
|-------------|--------|---------|
| Development | SQLite | `zenith.db` (local file, gitignored) |
| Production | PostgreSQL | via `DATABASE_URL` |

## License

MIT — see [LICENSE](LICENSE).

## Security

Report vulnerabilities per [SECURITY.md](SECURITY.md). Run checks before release:

```bash
python scripts/score_readiness.py
python scripts/github_preflight.py
python scripts/verify_security.py
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Deployment

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for production Docker and preflight steps.
