# Frontend SPA Technical Inventory

## 1. Single Page Application (SPA) Structure
Built using React, Vite, TypeScript, and Material UI (MUI).
*   **Root Entrypoint:** [frontend/src/main.tsx](file:///E:/deskreen-master/zenith_v5/frontend/src/main.tsx)
*   **Routing Layout Entrypoint:** [frontend/src/routes/index.tsx](file:///E:/deskreen-master/zenith_v5/frontend/src/routes/index.tsx)
*   **Theme configuration:** [frontend/src/theme.ts](file:///E:/deskreen-master/zenith_v5/frontend/src/theme.ts) (Configures MUI custom colors, typography, borders, and shadows)

---

## 2. Client-Side Routing & Gates
Routing is declared via `react-router-dom` in [frontend/src/routes/index.tsx](file:///E:/deskreen-master/zenith_v5/frontend/src/routes/index.tsx).

### Public Routes
*   `/` (Landing LandingPage)
*   `/login` (Cashier/Staff login page)
*   `/forgot-password` (Trigger reset tokens)
*   `/reset-password` (Apply new password verification)
*   `/register` (Organization workspace signup)
*   `/onboarding` (Define first currency/timezone parameters)
*   `/menu/:orgId/:tableSlug` (Public menu ordering system)
*   `/restaurant-order/:orgId/:tableSlug/:token` (Legacy QR link redirector)

### Platform Operator Protected Routes
Nested inside `PlatformLayout` and gated by `PlatformProtectedRoute` in [frontend/src/routes/PlatformProtectedRoute.tsx](file:///E:/deskreen-master/zenith_v5/frontend/src/routes/PlatformProtectedRoute.tsx).
*   `/platform/login` (Operator login)
*   `/platform/dashboard` (Stats metrics)
*   `/platform/tenants` (Active organization accounts listing)
*   `/platform/users` (Platform operator accounts listing)
*   `/platform/plans` (Define subscription packages)
*   `/platform/billing` / `/platform/subscriptions` (Track payments/invoices)
*   `/platform/support` (Support ticket tracking)
*   `/platform/security` (Monitor failed logins)
*   `/platform/analytics` / `/platform/system` / `/platform/backups` / `/platform/impersonation` (Infrastructure health, SQL dumps, and active read-only impersonations)

### Tenant Protected Routes
Nested inside `AppLayout` and gated by `ProtectedRoute` in [frontend/src/routes/ProtectedRoute.tsx](file:///E:/deskreen-master/zenith_v5/frontend/src/routes/ProtectedRoute.tsx).
*   `/app/dashboard` (Tenant-scoped metrics overview)
*   `/app/manager` (Owner audit trails and workspace configurations)
*   `/app/inventory` (Physical stock card directory)
*   `/app/sales` (Standard sales checkout ledger registers)
*   `/app/crm` (Contacts, deals, Kanban pipelines)
*   `/app/expenses` (Cash expenses registry)
*   `/app/invoices` (Draft to Paid invoicing workflows)
*   `/app/claims` (Employee reimbursement claims)
*   `/app/accounts` (Chart of accounts, general ledger, Trial Balance, P&L, and Balance Sheet)
*   `/app/hr` (Employee details, contracts, payroll, attendance)
*   `/app/users` (Add staff login profile members)
*   `/app/documents` (Digital files library indexing)
*   `/app/restaurant` (Kitchen and dining table grid POS operations)
*   `/app/settings` (Tenant settings updates)
*   `/app/reports` (Export business data runners)

---

## 3. Client Routing Security Gating
*   **Tenant Gate (`ProtectedRoute`):**
    *   Inspects URL path parameter and maps it to a module tag: `/app/sales` maps to `sales`.
    *   Queries `useAuthStore` to check if `user.can_access(module)` is true. If false, redirects to Access Denied.
    *   If route is `/app/restaurant`, reads `profile.business_type` and denies access if business type is not a food service.
*   **Platform Operator Gate (`PlatformProtectedRoute`):**
    *   Queries `usePlatformAuthStore` and redirects operator to `/platform/login` if session is invalid.

---

## 4. State Management (Zustand Stores)
*   **Tenant State Store (`useAuthStore`):**
    *   **File:** [frontend/src/store/authStore.ts](file:///E:/deskreen-master/zenith_v5/frontend/src/store/authStore.ts)
    *   **Tracks:** Authenticated `user` (profile, full_name, email, role, allowed_modules), active workspace `profile` (business_type, timezone, default currency, logo URL), and loading flags.
*   **Platform Operator State Store (`usePlatformAuthStore`):**
    *   **File:** [frontend/src/store/platformAuthStore.ts](file:///E:/deskreen-master/zenith_v5/frontend/src/store/platformAuthStore.ts)
    *   **Tracks:** Operator JWT, email, name, role (`platform_role`), and active session token JTI keys.
