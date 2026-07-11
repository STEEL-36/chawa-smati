# Platform Owner Verification — Live Check

**Executed:** 2026-07-11  
**Database:** `zenith.db`  
**Query:** `SELECT id,email,platform_role,is_active,password_hash,mfa_enabled FROM platform_users WHERE lower(email)='platform_owner@chawasmart.local'`

---

## Account: platform_owner@chawasmart.local

| Field | Verified value |
|-------|----------------|
| **Exists in database** | **Yes** |
| **ID** | 1 |
| **Email** | `platform_owner@chawasmart.local` |
| **Role** | `platform_owner` |
| **Active status** | `is_active = true` |
| **Password hash present** | **Yes** — prefix `$2b$12$` (bcrypt) |
| **MFA enabled** | `false` |

---

## Login proof (live HTTP)

```
POST http://127.0.0.1:8765/api/v1/platform/auth/login
Body: {"email":"platform_owner@chawasmart.local","password":"PlatformOwner1!"}
Response: HTTP 200
Body keys: access_token, refresh_token, user
```

Account credentials work against the running API.

---

## Separation from tenant users

- Row exists only in `platform_users` (1 row total)
- **Not** present in `organization_members` (platform operators are separate from tenant membership)
