# JWT Verification — Live Check

**Executed:** 2026-07-11 against `http://127.0.0.1:8765`

---

## 1. Platform login succeeds

```
POST /api/v1/platform/auth/login
HTTP 200
```

## 2. JWT generated

Response includes `access_token` and `refresh_token`.

## 3. Platform JWT payload (decoded from live token)

```json
{
  "sub": "platform_owner@chawasmart.local",
  "platform_user_id": 1,
  "platform_role": "platform_owner",
  "type": "platform",
  "token_kind": "access",
  "jti": "2538de1bb70547c194250093d6ed4889",
  "exp": 1783770053
}
```

**`type: "platform"` — CONFIRMED** in live token.

---

## 4. Tenant JWT payload (decoded from live token)

Test user: `verify-admin-c71b8dba@example.com` (tenant admin, org 808)

```json
{
  "sub": "verify-admin-c71b8dba@example.com",
  "uid": 794,
  "oid": 808,
  "user_id": 794,
  "organization_id": 808,
  "role": "admin",
  "type": "tenant",
  "token_kind": "access",
  "exp": 1783770057
}
```

**`type: "tenant"` — CONFIRMED** in live token.

---

## 5. Tokens are different

| Check | Result |
|-------|--------|
| Platform vs tenant `access_token` strings differ | **Yes** |
| Platform token rejected on tenant API | **401** |
| Tenant token rejected on platform API | **401** |

JWT separation is **proven working** in the running application.

---

## Impersonation token (live)

When impersonation started, issued tenant-scoped token additionally contains:
- `impersonation: true`
- `impersonation_read_only: true`
- `impersonation_by: 1`

(Verified via impersonation flow; mutations blocked with HTTP 403.)
