# SaaS Control Plane — API Design

Base prefix: `/api/v1/platform`  
Auth: `Authorization: Bearer <platform_access_token>`

## Phase 1 — Platform Auth

| Method | Path | Auth | Body | Response |
|--------|------|------|------|----------|
| POST | `/platform/auth/login` | Public | `{email, password, mfa_code?}` | `{tokens, user}` |
| POST | `/platform/auth/logout` | Platform | — | `{message}` |
| POST | `/platform/auth/refresh` | Public | `{refresh_token}` | `{access_token, refresh_token}` |
| POST | `/platform/auth/reset-password` | Public | `{token, password, confirm}` | `{message}` |
| GET | `/platform/auth/me` | Platform | — | `{user, role}` |

## Phase 2 — Tenant Registry

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| GET | `/platform/tenants` | owner, support, billing | List with search/filter |
| GET | `/platform/tenants/{id}` | owner, support, billing | Detail + usage + subscription |
| PATCH | `/platform/tenants/{id}/status` | owner, support | `{status}` |
| PATCH | `/platform/tenants/{id}/plan` | owner, billing | `{plan_id}` |

## Phase 3 — Dashboard

| Method | Path | Description |
|--------|------|-------------|
| GET | `/platform/dashboard` | KPIs, growth, health |

## Phase 4 — (included in tenants)

Search/filter query params on `GET /platform/tenants`:
- `q` — name/slug/email
- `status` — trial|active|suspended|expired|cancelled
- `plan` — plan code

## Phase 5 — User Management

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| GET | `/platform/users` | owner, support | All users; `?q=&tenant_id=&role=admin` |
| GET | `/platform/users/{id}` | owner, support | User detail + memberships |
| POST | `/platform/users/{id}/reset-password` | owner, support | `{new_password}` |
| POST | `/platform/users/{id}/deactivate` | owner, support | Global deactivate |
| POST | `/platform/users/{id}/force-logout` | owner, support | Revoke sessions (tenant) |

## Phase 6 — Plans & Subscriptions

| Method | Path | Roles |
|--------|------|-------|
| GET | `/platform/plans` | all platform |
| POST | `/platform/plans` | owner, billing |
| PATCH | `/platform/plans/{id}` | owner, billing |
| GET | `/platform/subscriptions` | owner, billing |
| GET | `/platform/subscriptions/{id}` | owner, billing |
| PATCH | `/platform/subscriptions/{id}` | owner, billing |

## Phase 7 — Billing

| Method | Path | Roles |
|--------|------|-------|
| GET | `/platform/billing` | owner, billing |
| GET | `/platform/billing/payments` | owner, billing |
| POST | `/platform/billing/payments` | owner, billing | Manual payment record |
| POST | `/platform/billing/payments/{id}/approve` | owner, billing |

## Phase 8 — Support

| Method | Path | Roles |
|--------|------|-------|
| GET | `/platform/support/overview` | owner, support |
| GET | `/platform/support/audit-logs` | owner, support |
| GET | `/platform/support/failed-logins` | owner, support |
| GET | `/platform/support/activity` | owner, support |

## Phase 9 — Impersonation

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| POST | `/platform/tenants/{id}/impersonate` | owner | Returns read-only tenant token |
| POST | `/platform/impersonation/end` | owner | Ends active session |

## Phase 10 — Platform Audit

| Method | Path | Roles |
|--------|------|-------|
| GET | `/platform/audit` | owner, support, billing |

Query: `?action=&from=&to=&limit=`

## Tenant API Changes (Backward Compatible)

`POST /api/v1/auth/login` — tokens gain:
```json
{
  "type": "tenant",
  "token_kind": "access",
  "uid": 44,
  "oid": 15,
  "user_id": 44,
  "organization_id": 15,
  "role": "admin",
  "sub": "user@example.com"
}
```

Legacy tokens with `"type": "access"` remain valid.

## Error Codes

| Code | Meaning |
|------|---------|
| 401 | Missing/invalid token |
| 403 | Wrong principal type or insufficient platform role |
| 404 | Resource not found |
| 422 | Validation error |
