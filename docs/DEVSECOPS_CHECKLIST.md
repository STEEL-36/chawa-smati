# DevSecOps Security Checklist — Chawa Smati

Use before every production release.

## CI/CD gates (automated)

- [ ] `python scripts/verify_security.py` — all checks pass
- [ ] `pytest tests/` — security test suite green
- [ ] `pip-audit -r requirements.txt --fail-on critical` — no critical CVEs
- [ ] Semgrep (`.semgrep.yml`) — no ERROR findings
- [ ] Gitleaks — no secrets in diff
- [ ] CodeQL — no new critical/high alerts

## Dependency hygiene

- [ ] Regenerate `sbom-requirements.txt` (`pip freeze`)
- [ ] Review Dependabot / pip-audit medium+ findings
- [ ] Pin major dependency upgrades in staging first

## Container & infrastructure

- [ ] Docker images scanned (Trivy / Grype) before deploy
- [ ] `POSTGRES_PASSWORD`, `S3_SECRET_KEY`, signing secrets from vault — not defaults
- [ ] nginx TLS + HSTS in front of app
- [ ] Redis enabled for multi-instance rate limiting

## Secrets

- [ ] No `.env` committed
- [ ] `DOWNLOAD_SIGNING_SECRET` and `QR_SIGNING_SECRET` rotated on compromise
- [ ] Production `BIZTRACK_ALLOW_PUBLIC_REGISTER=false`

## Pre-deploy smoke

- [ ] `python scripts/preflight_prod.py` (if available)
- [ ] Signed upload download works
- [ ] Unsigned restaurant QR rejected in production mode
- [ ] Login lockout after 5 failures

## Workflows

| Workflow | File |
|----------|------|
| Security verify + pip-audit + Semgrep + Gitleaks | `.github/workflows/security.yml` |
| CodeQL SAST | `.github/workflows/codeql.yml` |
