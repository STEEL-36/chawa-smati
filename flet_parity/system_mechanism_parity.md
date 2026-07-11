# System overall working mechanism — Flet parity

**Date:** 2026-07-10  
**Tree:** `E:\deskreen-master\zenith_v5`

## Goal

Match Flet’s **cross-module wiring**: shared services, sibling-module reads/writes, and HTTP gates that mirror `ROLE_ACCESS` — without redesigning UI.

## Mechanism (same as Flet `main.py`)

| Concern | Flet | API / React |
|--------|------|-------------|
| Accounts P&L | `accounts.set_finance_service(finance)` | `get_accounts_service` binds Finance |
| Sales → GL | `SalesService(..., accounts=accounts)` | Same in deps |
| Invoices → AR | `InvoiceService(auth, accounts=accounts)` | Same in deps |
| Restaurant → sales/invoices/inv | Wired in `main.py` | `get_restaurant_service` |
| Service RBAC | Soft / UI-driven | `@guarded_service` + `unguarded_methods` + `require_any_module_access` |
| HTTP RBAC | N/A (single process) | FastAPI `require_module` / lookup deps |

## Guards unlocked for sibling modules

- **Inventory** — catalog reads + `update_stock` + transfer approve/reject (manager)
- **Sales** — aggregates + discount queue (manager/users); module `sales|restaurant`
- **Invoices** — create/line/confirm/paid for restaurant POS
- **Accounts** — `post_*_journal` from sales/invoices
- **HR** — claims/leave/employees/depts for Claims, Accounts, Manager
- **Users** — `get_by_id` / `get_all_users` for discount allowance + staff picker
- **Expense limits** — `manager|accounts`; `check_limit` unguarded
- **Letter templates** — `documents|hr`
- **Claim routing** — `settings|claims`; Settings writes, Documents reads

## Product catalogs (roles without `inventory`)

- `GET /sales/products`
- `GET /invoices/products`
- `GET /restaurant/products`

Frontend sales / invoices / restaurant pickers use these instead of `/inventory/products`.

## Accounts expense limits

- `GET|POST|DELETE /accounts/expense-limits` (accounts module)
- Accounts UI uses `/accounts/expense-limits` (not `/users/...`)
