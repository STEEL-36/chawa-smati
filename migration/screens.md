# Phase 1 — Screens Inventory (Flet Reference)

Every screen must be analyzed before React recreation. Source of truth: `ui/` + `main.py` routing.

**Convention:** For each screen — Layout · Colors · Components · Behavior · Permissions · Actions.

---

## A. Public / Auth

### A1. Landing — `ui/landing.py` → `build_landing`

| Aspect | Spec |
|--------|------|
| Layout | Full-bleed marketing: hero, features, FAQ, footer; compact phone layout |
| Colors | Theme `P(*)` + brand logo; light/dark toggle |
| Components | Brand logo, CTAs (Start Free Trial / Sign In), section blocks, FAQ rows |
| Behavior | `on_login` → login; `on_register` → register (if public registration allowed) |
| Permissions | Public |
| Actions | Login, Register (gated), theme toggle |

### A2. Login — `ui/auth_views.py` → `build_login`

| Aspect | Spec |
|--------|------|
| Layout | Centered card (~380px), back to landing |
| Components | Email, password, MFA code (hidden until required), Sign In, trial link |
| Behavior | `auth.login`; show MFA field on “mfa code required”; success → app or onboard |
| Permissions | Public |
| Actions | Sign In, Start Free Trial, Back |

### A3. Register — `build_register`

| Aspect | Spec |
|--------|------|
| Layout | Centered card; password rules helper text |
| Components | Full name, email, password, confirm |
| Behavior | `auth.register` → onboarding |
| Permissions | Public registration flag |
| Actions | Start Free Trial, Sign In link |

### A4. Onboarding — `build_onboarding`

| Aspect | Spec |
|--------|------|
| Layout | Step indicator (Account → Workspace → Done); form card |
| Components | Workspace name, type dropdown, currency, VAT %, timezone; quick workspace shortcut |
| Behavior | `auth.save_profile` / `create_workspace` → app shell |
| Permissions | Authenticated, no org yet |
| Actions | Continue / Create workspace |

### A5. Public restaurant menu — `main.py` signed route

| Aspect | Spec |
|--------|------|
| Layout | Standalone order page (no app shell) |
| Behavior | Verify signed QR; place guest order; status refresh |
| Permissions | Public with valid signature |

---

## B. App shell screens

### B1. Dashboard — `ui/main_views.py` → `build_dashboard`

| Aspect | Spec |
|--------|------|
| Layout | KPI row (speedometer / modern / classic toggle), finance grid, activity, low stock, inventory snapshot, quick links |
| Colors | Green/red/amber KPI accents; card borders |
| Components | KPI cards, rings/speedometers, activity list, product rows, OutlinedButtons to CRM/Accounts |
| Behavior | `FinanceService.summary`, `recent_activity`, inventory low stock |
| Permissions | `dashboard` |
| Actions | Navigate to modules via quick links |

### B2. Inventory — `build_inventory`

| Aspect | Spec |
|--------|------|
| Layout | Add product form + list; transfer request/approve panels by role |
| Components | Fields (name, prices, stock, min), transfer qty/note, pending in/out lists |
| Behavior | CRUD products; inter-org transfer request/approve |
| Permissions | `inventory` (+ elevated roles for approve) |
| Actions | Add product, request transfer, approve/reject |

### B3. Sales — `build_sales`

| Aspect | Spec |
|--------|------|
| Layout | Sale form + history; restaurant cashier affordances when applicable |
| Components | Product select, qty, optional price, discount requests, CRM/Accounts quick links |
| Behavior | Record sale (stock decrement); discount workflow |
| Permissions | `sales` |
| Actions | Record sale, request discount, navigate CRM/Accounts |

### B4. Expenses — `build_expenses`

| Aspect | Spec |
|--------|------|
| Layout | Add expense form + list |
| Components | Title, amount, category dropdown |
| Behavior | Limit checks via `ExpenseLimitService` |
| Permissions | `expenses` |
| Actions | Add expense |

### B5. Invoices — `ui/invoice_view.py` → `build_invoices`

| Aspect | Spec |
|--------|------|
| Layout | List ↔ detail modes; line editor; PDF actions |
| Components | Customer fields, lines, VAT/discount, status badges, pagination |
| Behavior | Draft → confirm → pay / cancel; PDF generate/download |
| Permissions | `invoices` |
| Actions | Create, edit lines, status transitions, PDF |

### B6. CRM — `ui/crm_view.py` → `build_crm`

| Aspect | Spec |
|--------|------|
| Layout | Tabs: contacts / pipeline / activities (+ reports) |
| Components | Stage columns, contact rows, activity list, KPI host |
| Behavior | JSON-backed org store; stage moves; exports |
| Permissions | `crm` |
| Actions | CRUD contacts/opportunities/activities; export |

### B7. Accounts — `ui/accounts_view.py` → `build_accounts`

| Aspect | Spec |
|--------|------|
| Layout | Horizontal tabs + view preset (Analyst / Audit / Manager / Executive) |
| Tabs | Chart of Accounts, Expense Limits, Journal Entries, Bills, Expense Claims, Documents, Bank Accounts, Budgets, Assets, Reports, Owe & Owed |
| Components | Speedometer cards, graph bars, journal line editor, bank reconcile, report filters |
| Behavior | GL + finance-aligned P&L when finance bound |
| Permissions | `accounts` (+ role gates on elevated actions) |
| Actions | Full GL/AP/bank/budget/asset/claim/document ops |

### B8. My Claims — `ui/claims_view.py` → `build_my_claims`

| Aspect | Spec |
|--------|------|
| Layout | Submit form + personal claim list |
| Behavior | Draft claims; status display |
| Permissions | `claims` |
| Actions | Submit claim |

### B9. HR — `ui/hr_view.py` → `build_hr`

| Aspect | Spec |
|--------|------|
| Tabs | Employees, Contracts, Departments, Attendance, Leave, Payroll, Recruitment, Appraisals, Expense Claims |
| Behavior | Full HR CRUD + approvals where role allows |
| Permissions | `hr` |
| Actions | Per-tab CRUD / approve |

### B10. Staff Accounts — `ui/users_view.py` → `build_users`

| Aspect | Spec |
|--------|------|
| Tabs | User Management (admin), Expense Limits (admin), Discount Requests (admin/manager) |
| Behavior | Create staff, role change, activate, password reset, limits, discount approve |
| Permissions | `users` |
| Actions | As above |

### B11. Documents — `ui/documents_view.py` → `build_documents`

| Aspect | Spec |
|--------|------|
| Layout | My docs / inbox / templates |
| Behavior | Upload (picker or direct upload), recipient role routing, ack/archive |
| Permissions | `documents` |
| Actions | Upload, send, download, template manage |

### B12. Manager Ops — `ui/manager_view.py` → `build_manager_hub`

| Aspect | Spec |
|--------|------|
| Layout | KPI row, alerts, approval queue with filters, low stock, overdue, staffing, handover, checklist; embeds report-only Admin Portal |
| Behavior | Approve/reject discounts, transfers, claims, leave; SLA metrics; handover log |
| Permissions | `manager` |
| Actions | Queue decisions, refresh, reports |

### B13. Restaurant Ops — `ui/restaurant_view.py` → `build_restaurant_ops`

| Aspect | Spec |
|--------|------|
| Layout | Multi-panel ops: tables, tickets, kitchen, day menu, branding, QR, settlement |
| Behavior | JSON store per org; public QR links; POS → kitchen → settle |
| Permissions | `restaurant` + restaurant business type |
| Actions | Table/ticket/menu/order/settle/QR |

### B14. Admin Portal — `ui/settings_view.py` → `build_settings`

| Aspect | Spec |
|--------|------|
| Tabs | Workspace Profile, Company Logo, Business Details*, Branding Studio*, User Management, Expense Limits, Claim Routing, Security (*admin) |
| Also | Report-only mode for Manager hub (`report_only=True`) |
| Behavior | Org settings, logo upload (signed preview URL), MFA, branding studio, business reports |
| Permissions | `settings` (or report embed under manager) |
| Actions | Save profile/branding, upload logo, MFA, routing, limits, reports |

---

## C. Screen → React mapping checklist

| Flet builder | React page (existing parallel stack) | Fidelity status |
|--------------|--------------------------------------|-----------------|
| `build_landing` | `LandingPage` | Needs visual parity pass |
| `build_login` | `LoginPage` | Needs parity |
| `build_register` | `RegisterPage` | Needs parity |
| `build_onboarding` | `OnboardingPage` | Needs parity |
| `build_dashboard` | `DashboardPage` | Structure differs (toggle modes) — align to Flet |
| `build_inventory` | `InventoryPage` | Needs parity |
| `build_sales` | `SalesPage` | Needs parity |
| `build_expenses` | `ExpensesPage` | Needs parity |
| `build_invoices` | `InvoicesPage` | Needs parity |
| `build_crm` | `CrmPage` | Needs parity |
| `build_accounts` | `AccountsPage` | Needs tab/preset parity |
| `build_my_claims` | `ClaimsPage` | Needs parity |
| `build_hr` | `HrPage` | Needs tab parity |
| `build_users` | `UsersPage` | Needs parity |
| `build_documents` | `DocumentsPage` | Needs parity |
| `build_manager_hub` | `ManagerPage` | Needs parity |
| `build_restaurant_ops` | `RestaurantPage` | Needs parity |
| `build_settings` | `SettingsPage` | Needs tab parity |
| Public menu | `PublicMenuPage` | Needs parity |

**Rule:** Before editing a React page, re-read the Flet builder and update this file’s notes for that screen.
