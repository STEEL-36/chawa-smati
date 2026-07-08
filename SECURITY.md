# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |

## Reporting a vulnerability

**Do not** open public GitHub issues for security vulnerabilities.

Email: **security@chawasmati.com** (replace with your security contact before public launch)

Include:

- Description and impact
- Steps to reproduce
- Affected version / commit
- Suggested fix (if any)

We aim to acknowledge reports within **3 business days** and provide a remediation timeline for confirmed issues.

## Secure development

- Run `python scripts/verify_security.py` and `pytest tests/ -q` before releases
- Run `python scripts/github_preflight.py` before pushing
- Never commit `.env`, databases, `uploads/`, or `invoices/`
- Production requires PostgreSQL, signing secrets, and `BIZTRACK_ENV=production`

See [`docs/SECURITY.md`](docs/SECURITY.md) and [`docs/SECURITY_AUDIT_REPORT.md`](docs/SECURITY_AUDIT_REPORT.md).
