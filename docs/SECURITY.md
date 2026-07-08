# BizTrack Security Guide

Industry-standard security practices for multi-tenant BizTrack deployments (~5,000 businesses).

References: [OWASP Multi-Tenant Security](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html), OWASP Top 10.

---

## Security scorecard

| Area | Status | Action |
|------|--------|--------|
| Password hashing (bcrypt 12 only) | ✅ | Legacy SHA256 rejected — admin reset required |
| Registration lockdown | ✅ | Server + UI enforce `BIZTRACK_ALLOW_PUBLIC_REGISTER` |
| Login rate limiting | ✅ | 5 failures → 15 min lockout (Redis or in-memory) |
| RBAC at service layer | ✅ | Admin/manager on user mgmt; module check on views |
| Tenant isolation | ✅ | `organization_id` in services + **PostgreSQL RLS** |
| Upload size + extension limits | ✅ | Logos, documents, staff files, letter templates |
| Nginx rate limits + headers | ✅ | Deploy `deploy/nginx/biztrack.conf.example` |
| TLS / HTTPS | ⚠️ | **Required** — `certbot --nginx` on production server |
| Docker secrets | ✅ | Compose requires strong `POSTGRES_PASSWORD` + `S3_SECRET_KEY` |
| Audit logging | ✅ | `audit_logs` table (login, password reset, user create) |
| 2FA / SSO | ❌ | Future enterprise feature |

---

## Production checklist (before go-live)

### 1. Environment

```bash
BIZTRACK_ENV=production
BIZTRACK_ALLOW_PUBLIC_REGISTER=false
DATABASE_URL=postgresql+psycopg://...
POSTGRES_PASSWORD=<strong-random-32+chars>
S3_SECRET_KEY=<strong-random>
ZENITH_QR_BASE_URL=https://your-domain.com
LOGIN_MAX_ATTEMPTS=5
LOGIN_LOCKOUT_SECONDS=900
```

Run: `python scripts/preflight_prod.py`

### 2. Network

- [ ] HTTPS only (redirect HTTP → HTTPS)
- [ ] Firewall: ports 80/443 public; **5432, 6379, 9000 blocked** from internet
- [ ] BizTrack app on `127.0.0.1:8080` behind nginx (not exposed directly)
- [ ] MinIO console (9001) **not** public

### 3. Authentication

- Passwords: 8+ chars, upper, lower, digit, special character
- bcrypt cost factor **12**
- After **5** failed logins → **15 min** lockout (per email)
- Disable open registration unless you want self-serve signups

### 4. Authorization (RBAC)

Roles: `admin`, `manager`, `accountant`, `sales`, `inventory`, `hr`, restaurant roles.

- Module access defined in `models/models.py` → `ROLE_ACCESS`
- Service layer enforces admin/manager for user/password operations
- UI nav hides unauthorized modules; server also checks on view load

### 5. Multi-tenant isolation

Every query includes `organization_id` from the authenticated session.

**PostgreSQL Row Level Security (RLS)** is enabled automatically on production startup:

- Tenant tables use policy: `organization_id = app_current_org_id()`
- `invoice_lines` isolated via parent invoice
- Session sets `SET LOCAL app.current_org_id` per transaction (`database/tenant_context.py`)

Migrations and SQLite dev skip RLS.

### 6. File uploads

| Type | Max size | Allowed types |
|------|----------|---------------|
| Logo | 5 MB | PNG, JPG, WebP (SVG discouraged in PDFs) |
| Documents | 25 MB | PDF, Office, images |
| Exports | 50 MB | Generated server-side |

Files stored in MinIO/S3 in production — not world-readable buckets.

### 7. Public restaurant QR orders

- Unauthenticated by design (customer phones scan QR)
- Rate-limited: max orders per table per hour
- Menu exposure is intentional — use signed/table-specific tokens for higher security (future)

### 8. Nginx / TLS

Use `deploy/nginx/biztrack.conf.example` which includes:

- Rate limiting (30 req/s general, 15 req/min auth)
- `Strict-Transport-Security`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`
- TLS 1.2+ (add Certbot SSL block)

```bash
sudo certbot --nginx -d app.yourdomain.com
```

### 9. Secrets management

- Never commit `.env`
- Rotate `POSTGRES_PASSWORD`, `S3_SECRET_KEY` after first deploy
- Use cloud secret managers (AWS Secrets Manager, Azure Key Vault) at scale

### 10. Monitoring & incident response

- Log failed logins, password resets, cross-tenant access errors
- Alert on disk >80%, failed health checks
- Document breach response (GDPR: 72h notification if EU users)

---

## What was hardened in code

| Fix | File |
|-----|------|
| Server-side registration gate | `services/services.py` |
| Login rate limiting | `utils/security.py` + `AuthService.login` |
| Password reset IDOR fix (workspace membership) | `UserManagementService` |
| Admin/manager RBAC on user ops | `UserManagementService` |
| Module access on view load | `main.py` |
| No stack traces in production UI | `main.py` |
| Document upload limits | `services/services.py` |
| QR order flood protection | `main.py` |
| PostgreSQL RLS policies | `database/migrations.py` → `ensure_postgres_rls()` |
| Audit log table + events | `utils/audit.py`, `audit_logs` table |
| bcrypt-only passwords | `services/services.py` → `_pw_verify` |
| Docker secrets required | `docker-compose.yml`, `preflight_prod.py` |
| Security headers in nginx | `deploy/nginx/biztrack.conf.example` |
| Docker: registration off by default | `docker-compose.yml` |

---

## Related docs

- [`PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md)
- [`SCALING.md`](SCALING.md)
- [`START_PRODUCT.md`](START_PRODUCT.md)
