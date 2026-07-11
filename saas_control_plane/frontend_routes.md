# SaaS Control Plane — Frontend Routes

Stack: React + TypeScript + MUI (matches existing ERP shell styling).

## Public Platform Routes

| Route | Page | Purpose |
|-------|------|---------|
| `/platform/login` | `PlatformLoginPage` | Platform operator sign-in |

## Protected Platform Routes

Guard: `PlatformProtectedRoute` — checks `platform_access_token` + `/platform/auth/me`.

Layout: `PlatformLayout` — sidebar nav matching `AppLayout` tokens, labeled "Platform Control".

| Route | Page | Roles |
|-------|------|-------|
| `/platform` | redirect → `/platform/dashboard` | all |
| `/platform/dashboard` | `PlatformDashboardPage` | all |
| `/platform/tenants` | `PlatformTenantsPage` | owner, support, billing |
| `/platform/tenants/:id` | `PlatformTenantDetailPage` | owner, support, billing |
| `/platform/users` | `PlatformUsersPage` | owner, support |
| `/platform/plans` | `PlatformPlansPage` | owner, billing |
| `/platform/subscriptions` | `PlatformSubscriptionsPage` | owner, billing |
| `/platform/billing` | `PlatformBillingPage` | owner, billing |
| `/platform/support` | `PlatformSupportPage` | owner, support |
| `/platform/audit` | `PlatformAuditPage` | all |

## Token Storage

| Key | Purpose |
|-----|---------|
| `platform_access_token` | Platform API bearer |
| `platform_refresh_token` | Platform refresh |
| `access_token` | Tenant ERP (unchanged) |
| `refresh_token` | Tenant ERP (unchanged) |

Platform and tenant sessions are **independent**. Logging into platform does not clear tenant tokens and vice versa.

## API Client

`frontend/src/services/platformApi.ts` — axios instance with platform token interceptor; refresh via `/platform/auth/refresh`.

## Styling Rules

- Reuse `BrandLogo`, theme from `ThemeContext`
- Card + DataTable patterns from `UsersPage` / `SettingsPage`
- No landing page changes
- No `/app/*` route changes

## Navigation Entry

Platform login linked from footer of `LoginPage` as subtle "Platform operator sign in" — does not affect tenant login UX.

## Impersonation UX

From tenant detail → "View as read-only" opens `/app/dashboard` in new tab with impersonation token stored as `access_token` temporarily, with banner "Read-only impersonation session".
