# SaaS Control Plane — Database Design

All new tables. **No changes** to existing ERP table columns (except reading `organizations`).

## Platform Identity

### `platform_users`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| email | UK | Global operator email |
| full_name | | |
| password_hash | | bcrypt |
| platform_role | | `platform_owner`, `platform_support`, `platform_billing` |
| is_active | bool | |
| mfa_secret | | TOTP secret |
| mfa_enabled | bool | Required for `platform_owner` |
| created_at | datetime | |
| last_login_at | datetime nullable | |

**Relationships:** → `platform_sessions`, `platform_audit_logs`  
**Never** FK to `users` or `organization_members`.

### `platform_sessions`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| platform_user_id | FK | |
| access_jti | | JWT ID for access token |
| refresh_jti | | JWT ID for refresh token |
| expires_at | datetime | Refresh expiry |
| revoked_at | datetime nullable | Force logout |
| ip_address | | |
| user_agent | | |
| created_at | datetime | |

### `platform_audit_logs`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| platform_user_id | FK nullable | |
| action | | e.g. `tenant.suspend` |
| resource_type | | `tenant`, `user`, `plan` |
| resource_id | | |
| details | text | JSON/text |
| ip_address | | |
| created_at | datetime | Append-only |

## Tenant Registry (SaaS)

### `plans`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| code | UK | `starter`, `professional`, `enterprise` |
| name | | Display name |
| max_users | int | Entitlement |
| max_storage_mb | int | |
| max_branches | int | |
| max_reports | int | |
| price_monthly | float | |
| is_active | bool | |

### `subscriptions`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| organization_id | FK UK | One active sub per org |
| plan_id | FK | |
| status | | `trial`, `active`, `suspended`, `expired`, `cancelled` |
| started_at | datetime | |
| renewal_at | datetime nullable | |
| expires_at | datetime nullable | |
| created_at | datetime | |

### `tenant_status`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| organization_id | FK UK | Mirrors org lifecycle |
| status | | `trial`, `active`, `suspended`, `expired`, `cancelled` |
| updated_at | datetime | |
| updated_by_platform_user_id | FK nullable | |

### `tenant_usage`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| organization_id | FK UK | |
| user_count | int | Synced on demand |
| storage_bytes | int | From `settings_json` / quota |
| last_activity_at | datetime nullable | |
| updated_at | datetime | |

### `tenant_billing_profiles`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| organization_id | FK UK | |
| billing_email | | |
| billing_name | | |
| payment_method | | `manual`, `gateway` (future) |
| notes | text | |
| updated_at | datetime | |

### `payments`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| subscription_id | FK | |
| organization_id | FK | Denormalized for queries |
| amount | float | |
| currency | | Default USD |
| status | | `pending`, `approved`, `failed`, `refunded` |
| paid_at | datetime nullable | |
| approved_by_platform_user_id | FK nullable | Manual approval |
| notes | text | |
| created_at | datetime | |

### `platform_impersonation_sessions`
| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| platform_user_id | FK | |
| organization_id | FK | |
| started_at | datetime | |
| ended_at | datetime nullable | |
| read_only | bool | Default true |
| ip_address | | |

## Existing Tables (Read/Write by Platform)

| Table | Platform use |
|-------|--------------|
| `organizations` | List tenants; toggle `is_active` on suspend |
| `users` | Cross-tenant user search; password reset |
| `organization_members` | Count users; find tenant admins |
| `audit_logs` | Support view (read-only) |

## Migration Strategy

1. `Base.metadata.create_all()` creates new tables
2. `ensure_platform_saas_tables()` — idempotent column checks
3. `seed_default_plans()` — Starter, Professional, Enterprise
4. `seed_default_platform_owner()` — env `PLATFORM_OWNER_EMAIL` / `PLATFORM_OWNER_PASSWORD`
5. `backfill_tenant_registry()` — one row per existing `organizations` id
