# Phase 1 — Modules Map

Maps every required module to Flet UI, service class, RBAC key, and target React/API surfaces.

**Required modules (mission):** Dashboard, Sales, Inventory, CRM, Expenses, Invoices, Accounts, HR, Documents, Claims, Restaurant, Users, Settings, Manager — **none may be removed.**

---

## 1. Module matrix

| Module key | Nav label | Flet builder | Primary service(s) | Data |
|------------|-----------|--------------|--------------------|------|
| `dashboard` | Dashboard | `build_dashboard` | `FinanceService`, `InventoryService` | Aggregates |
| `manager` | Manager Ops | `build_manager_hub` | Sales, Inventory, HR, Users, Accounts, Limits, Logo, Routing | Queue + embeds reports |
| `inventory` | Inventory | `build_inventory` | `InventoryService` | `products`, transfers |
| `sales` | Sales | `build_sales` | `SalesService`, Inventory, Users, Invoices | `sales`, discount_requests |
| `crm` | CRM | `build_crm` | `ReportingService` + org JSON | `settings_json` / files |
| `expenses` | Expenses | `build_expenses` | `ExpenseService`, Limits | `expenses` |
| `invoices` | Invoices | `build_invoices` | `InvoiceService`, Inventory, Logo | `invoices`, lines, PDF |
| `claims` | My Claims | `build_my_claims` | `HRService` (claims) | `expense_claims` |
| `accounts` | Accounts | `build_accounts` | `AccountsService`, Finance, HR, Limits, Users, Invoices, Reporting | GL + related |
| `hr` | Human Resources | `build_hr` | `HRService` | HR tables |
| `users` | Staff Accounts | `build_users` | `UserManagementService`, Limits, Sales | members, limits, discounts |
| `documents` | Documents | `build_documents` | StaffDocument, LetterTemplate, ClaimRouting | docs, templates |
| `restaurant` | Restaurant Ops | `build_restaurant_ops` | Inventory, Sales, Invoices + JSON store | restaurant JSON |
| `settings` | Admin Portal | `build_settings` | Auth, Users, Logo, Routing, Limits, Accounts, Reporting | org settings |

Auth/public (not in sidebar): Landing, Login, Register, Onboarding, Public restaurant menu.

---

## 2. RBAC — `ROLE_ACCESS` (source of truth)

From `models/models.py` — **do not invent new roles or module keys.**

| Role | Modules |
|------|---------|
| `admin` | dashboard, manager, inventory, sales, crm, expenses, invoices, accounts, hr, settings, documents, claims, users, restaurant |
| `manager` | same as admin **except** `settings` |
| `accountant` | dashboard, expenses, invoices, accounts, documents, claims |
| `sales` | dashboard, sales, crm, invoices, documents, claims, restaurant |
| `inventory` | dashboard, inventory, documents, claims, restaurant |
| `hr` | dashboard, hr, documents, claims |
| `restaurant_cashier` | dashboard, restaurant, sales, documents, claims |
| `restaurant_waiter` | dashboard, restaurant, documents, claims |
| `restaurant_kitchen` | dashboard, restaurant, documents, claims |

Enforcement layers to preserve:

1. UI: `user.can_access(module)` / nav filter  
2. Service: `@guarded_service(module)` + `require_workspace_roles(...)`  
3. API (target): `require_module()` dependency mirroring the same matrix  

Restaurant nav item also requires restaurant/food business type.

---

## 3. Service classes (reuse, don’t rewrite)

| Class | File | Responsibility |
|-------|------|----------------|
| `AuthService` | `services/services.py` | Identity, MFA, orgs, session |
| `UserManagementService` | same | Staff members, roles, passwords |
| `ExpenseLimitService` | same | Spend caps |
| `InventoryService` | same | Products, transfers |
| `SalesService` | same | Sales, discounts, GL hook |
| `ExpenseService` | same | Expenses |
| `FinanceService` | same | Dashboard aggregates |
| `InvoiceService` | same | Invoices + PDF |
| `AccountsService` | same | GL, bank, budgets, assets, docs |
| `HRService` | same | Full HR + claims |
| `CompanyLogoService` | same | Logo |
| `StaffDocumentService` | same | Staff documents |
| `LetterTemplateService` | same | Templates |
| `ClaimRoutingService` | same | Routing rules |
| `ReportingService` | `services/reporting.py` | Report runs |
| `JobService` | `services/job_service.py` | Background jobs |

---

## 4. Target API routers (parallel stack)

Expected FastAPI modules under `backend/app/api/v1/`:

`auth`, `dashboard`, `inventory`, `sales`, `expenses`, `invoices`, `accounts`, `hr`, `users`, `documents`, `claims`, `settings`, `crm`, `restaurant`, `manager`, `reports`, `organizations`, `uploads`, `public`

OpenAPI must document all of the above.

---

## 5. Target React pages (parallel stack)

`LandingPage`, `LoginPage`, `RegisterPage`, `OnboardingPage`, `DashboardPage`, `ManagerPage`, `InventoryPage`, `SalesPage`, `CrmPage`, `ExpensesPage`, `InvoicesPage`, `ClaimsPage`, `AccountsPage`, `HrPage`, `UsersPage`, `DocumentsPage`, `RestaurantPage`, `SettingsPage`, `ReportsPage`, `PublicMenuPage`, plus password reset pages if present.

Each page must be validated against the matching Flet builder in `screens.md` before sign-off.

---

## 6. Multi-tenancy checklist

- [ ] Organizations + members + roles  
- [ ] `organization_id` isolation on all tenant tables  
- [ ] Org switch updates JWT / session and UI modules  
- [ ] Postgres RLS in production  
- [ ] Cross-tenant inventory transfers remain first-class  
- [ ] CRM/Restaurant JSON scoped per org  

---

## 7. Non-negotiables

- Do not remove or rename module keys used in `ROLE_ACCESS`  
- Do not change role labels shown in Staff Accounts  
- Do not merge Admin Portal into Settings with different IA  
- Do not replace Manager Ops with a generic “Approvals” redesign  
