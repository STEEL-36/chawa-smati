# Platform Audit — Frontend Pages & Routes

**Router:** `frontend/src/routes/index.tsx`  
**Shell:** `frontend/src/layouts/AppLayout.tsx`  
**Auth guard:** `frontend/src/routes/ProtectedRoute.tsx`  
**Audit date:** 2026-07-11

---

## Executive Summary

There is **no platform-owner, super-admin, or SaaS control-panel UI**. All authenticated routes live under `/app/*` and are **workspace-scoped**. The label "Admin Portal" refers to **tenant workspace administration**, not software-owner operations.

Marketing pricing on the landing page is **static UI only** — not connected to subscriptions or billing.

---

## Public Routes

| Route | Purpose | Accessible by |
|-------|---------|---------------|
| `/` | Marketing landing page (features, FAQ, **static pricing**) | Everyone |
| `/login` | Workspace user login | Everyone |
| `/register` | Self-service registration (env-gated in prod) | Everyone |
| `/forgot-password` | Password reset request | Everyone |
| `/reset-password` | Password reset completion | Everyone (with token) |
| `/onboarding` | Create first workspace after register | Authenticated users without workspace |
| `/menu/:orgId/:tableSlug` | Public restaurant menu / ordering | Public (HMAC token in query) |
| `/restaurant-order/:orgId/:tableSlug/:token` | Legacy QR redirect → `/menu/...` | Public |

**Files:** `LandingPage.tsx`, `LoginPage.tsx`, `RegisterPage.tsx`, `ForgotPasswordPage.tsx`, `ResetPasswordPage.tsx`, `OnboardingPage.tsx`, `PublicMenuPage.tsx`, `LegacyRestaurantOrderRedirect.tsx`

---

## Authenticated Workspace Routes (`/app/*`)

All routes require JWT + `ProtectedRoute` module check (`ROLE_ACCESS` mirror).

| Route | Page | Purpose | Accessible by |
|-------|------|---------|---------------|
| `/app` | redirect | → `/app/dashboard` | Any authenticated member |
| `/app/dashboard` | `DashboardPage` | Workspace KPIs | `dashboard` module roles |
| `/app/manager` | `ManagerPage` | Manager checklist, decision log | `manager` module |
| `/app/inventory` | `InventoryPage` | Products, stock, transfers | `inventory` module |
| `/app/sales` | `SalesPage` | POS / sales | `sales` module |
| `/app/crm` | `CrmPage` | CRM contacts/pipeline | `crm` module |
| `/app/expenses` | `ExpensesPage` | Expense entry | `expenses` module |
| `/app/invoices` | `InvoicesPage` | Customer invoices | `invoices` module |
| `/app/claims` | `ClaimsPage` | Expense claims | `claims` module |
| `/app/accounts` | `AccountsPage` | GL, journals, banking | `accounts` module |
| `/app/hr` | `HrPage` | Employees, departments, payroll, leave | `hr` module |
| `/app/users` | `UsersPage` | **Staff Accounts** — create users, roles, disable, reset passwords | `admin`, `manager` (`users` module) |
| `/app/documents` | `DocumentsPage` | Document library | `documents` module |
| `/app/restaurant` | `RestaurantPage` | Tables, kitchen, QR, staff orders | `restaurant` module + restaurant business type |
| `/app/settings` | `SettingsPage` | **Admin Portal** — branding, logo, claim routing, expense limits, user admin | `admin` only (`settings` module) |
| `/app/reports` | `ReportsPage` | Business reports (Finance & Billing = ERP reports) | `manager` module |

**Navigation labels** (`AppLayout.tsx`):
- `/app/users` → "Staff Accounts"
- `/app/settings` → "Admin Portal"

---

## Searched-For Pages — NOT FOUND

| Search term | Result |
|-------------|--------|
| Owner dashboard | **Not found** |
| Super admin dashboard | **Not found** |
| Platform dashboard | **Not found** |
| `/platform/*` routes | **Not found** |
| Tenant management pages | **Not found** |
| Subscription management UI | **Not found** (only landing `PLANS` marketing) |
| SaaS billing / payment UI | **Not found** |
| Cross-tenant user directory | **Not found** |
| Platform audit log viewer | **Not found** |
| Impersonation UI | **Not found** |

---

## "Admin" vs "Platform Owner" Disambiguation

| UI label | Actual meaning | File |
|----------|----------------|------|
| Admin Portal | Workspace settings for tenant `admin` role | `SettingsPage.tsx` L497 |
| Staff Accounts | Workspace user management | `UsersPage.tsx` |
| Administrator (role) | Highest **workspace** role in `ROLES` | `models/models.py` |

Workspace `admin` can:
- Manage branding, logo, profile (`SettingsPage.tsx`)
- Create/disable users, assign roles, reset passwords (`SettingsPage.tsx`, `UsersPage.tsx`)
- Configure claim routing and expense limits

Workspace `admin` **cannot**:
- See other organizations
- Suspend tenants
- Manage subscriptions
- Access platform-level routes (none exist)

---

## Static Marketing Pricing (Not Functional SaaS)

**File:** `frontend/src/pages/LandingPage.tsx` L70–92

```typescript
const PLANS = [
  { name: "Starter", price: "TZS 49 / month", ... },
  { name: "Growth", price: "TZS 149 / month", ... },
  { name: "Enterprise", price: "Custom", ... },
];
```

- Rendered in landing page pricing section (L634+)
- CTAs link to register/contact — **no plan selection, checkout, or entitlement enforcement**
- No backend tables or APIs back these plans

---

## Frontend RBAC Enforcement

**File:** `frontend/src/routes/ProtectedRoute.tsx`

- Maps URL segment → module key (`PATH_MODULE`)
- Calls `canAccess(module)` from auth store (mirrors `ROLE_ACCESS`)
- No platform-role checks exist
- No separate route tree for operators

**Auth store:** `frontend/src/store/authStore.ts` — loads `/auth/me` with `role`, `allowed_modules`, `organizations` (user's own workspaces only)

---

## API Surfaces Referenced by Frontend (Workspace Only)

| Frontend page | Backend prefix | Scope |
|---------------|----------------|-------|
| Users / Settings users tab | `GET/POST/PATCH /users` | Current org |
| Settings | `GET/PUT /settings/*` | Current org |
| HR departments | `GET/POST/DELETE /hr/departments` | Current org |
| Organizations switcher | `GET /organizations/mine` | User's memberships only |
| Auth | `POST /auth/login`, `/auth/me`, `/auth/switch-organization` | User identity |

**Missing frontend for SaaS:** any page calling `/platform/*`, `/admin/tenants`, `/subscriptions`, etc. — APIs do not exist.
