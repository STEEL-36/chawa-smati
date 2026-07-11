# Contributing

Thank you for improving Chawa Smati.

## Development setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -r backend/requirements.txt
python -m backend.run                    # API → http://127.0.0.1:8000
cd frontend && npm install && npm run dev  # UI → http://127.0.0.1:5173
```

## Before opening a PR

```bash
python scripts/github_preflight.py
python scripts/verify_security.py
pytest tests/ -q
```

## Guidelines

- Match existing code style and module patterns
- Never commit secrets, `.env`, databases, or `uploads/`
- Add tests for security-sensitive changes
- Update docs when changing env vars or deployment steps

## Branches

- `main` / `master` — stable
- Feature branches: `feature/short-description`
