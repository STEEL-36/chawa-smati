# Services Inventory

All business logic lives in `services/` and is consumed by FastAPI via `backend/app/deps.py` and `backend/app/services/`.

## Core Services (`services/services.py`)

| Service | Responsibility |
|---------|----------------|
| `AuthService` | Login, register, MFA, workspace, session |
| `UserManagementService` | CRUD users, roles, password reset |
| `ExpenseLimitService` | Per-role expense caps |
| `InventoryService` | Products, stock, transfers |
| `SalesService` | Sales, discounts, approvals |
| `ExpenseService` | Expense recording |
| `FinanceService` | Dashboard KPIs, P&L aggregation |
| `InvoiceService` | Invoice CRUD, PDF jobs |
| `AccountsService` | Chart of accounts, journals, bills, banking |
| `HRService` | Employees, payroll, leave, attendance |
| `CompanyLogoService` | Branding uploads |
| `StaffDocumentService` | HR documents |
| `LetterTemplateService` | Mail merge templates |
| `ClaimRoutingService` | Expense claim workflows |

## Additional Services

| Service | File | Storage |
|---------|------|---------|
| `RestaurantService` | `restaurant_service.py` | JSON files per org |
| `ReportingService` | `reporting.py` | `report_runs` table |
| `JobService` | `job_service.py` | `background_jobs` table |

## Service Layer (FastAPI)

`backend/app/services/` provides typed factory functions for dependency injection:

- `inventory.py`, `sales.py`, `finance.py`, `accounts.py`, `hr.py`, `restaurant.py`, `reporting.py`
- `base.py` — `BaseRepository` for future DB abstraction

## Guards

- `@guarded_service(module)` in `utils/service_guard.py`
- `require_workspace_roles()` for admin/manager actions
- `require_org_member()` for cross-tenant protection
