# SaaS Control Plane — Security Design

## Identity Separation

| Check | Enforcement |
|-------|-------------|
| Platform users ∉ `organization_members` | DB constraint: no code path adds platform emails to tenant tables |
| Tenant users cannot access `/platform/*` | `PlatformProtectedRoute` + API rejects tenant JWT |
| Platform tokens cannot call tenant mutating APIs | `get_current_auth` rejects `type=platform` |
| Tenant tokens cannot call platform APIs | `get_current_platform_user` rejects `type=tenant` |

## JWT

### Platform access token
```json
{
  "type": "platform",
  "token_kind": "access",
  "platform_user_id": 1,
  "platform_role": "platform_owner",
  "sub": "owner@chawasmart.local",
  "jti": "<uuid>",
  "exp": 1234567890
}
```

### Tenant access token (new)
```json
{
  "type": "tenant",
  "token_kind": "access",
  "user_id": 44,
  "organization_id": 15,
  "uid": 44,
  "oid": 15,
  "role": "admin",
  "sub": "admin@example.com",
  "exp": 1234567890
}
```

### Legacy tenant token (still valid)
```json
{
  "type": "access",
  "uid": 44,
  "oid": 15,
  "role": "admin"
}
```

## MFA

| Role | MFA |
|------|-----|
| `platform_owner` | **Required** at login when `mfa_enabled=true` |
| `platform_support` | Optional |
| `platform_billing` | Optional |

Reuses TOTP pattern from tenant MFA (`pyotp`).

## Session Revocation

- Platform: `platform_sessions.revoked_at` checked on each request via `jti`
- Tenant force-logout: increment token version or session block list (platform stores revoked user_id+timestamp in `platform_audit_logs` + optional redis)

Initial implementation: platform sessions table revocation for platform users; tenant force-logout sets `users.is_active=false` or membership `is_active=false` per spec action.

## Impersonation

- Only `platform_owner`
- Creates `platform_impersonation_sessions` record
- Issues tenant JWT with claims:
  - `impersonation: true`
  - `impersonation_read_only: true`
  - `impersonation_by: <platform_user_id>`
- Middleware `ImpersonationReadOnlyMiddleware` blocks POST/PUT/PATCH/DELETE on `/api/v1/*` when read_only claim set
- All impersonation events in `platform_audit_logs`

## Tenant Isolation

Platform services that read tenant data:
- Use explicit `organization_id` filters
- **Do not** call `hydrate_auth` for cross-tenant browsing
- **Do not** disable RLS — set `set_tenant_org_id` only for impersonation token requests

ERP tenant routes unchanged — existing RLS + `_org_id(auth)` remain sole path for normal tenant operations.

## Audit

Every platform mutation calls `platform_audit_log()`:
- tenant.suspend / tenant.activate
- plan.change
- user.password_reset
- user.deactivate
- impersonation.start / impersonation.end
- payment.approve

## Production

- Seed platform owner via env vars only in dev/staging
- `PLATFORM_OWNER_PASSWORD` must meet same rules as tenant passwords
- Platform routes excluded from public OpenAPI examples in production docs (optional)
