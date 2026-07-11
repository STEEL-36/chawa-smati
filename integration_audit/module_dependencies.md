# Module Dependencies — Integration Audit

**Date:** 2026-07-10  
**Scope:** React/FastAPI stack `E:\deskreen-master\zenith_v5`  
**Focus:** Data propagation only (UI parity ignored)  
**Event bus:** None — cross-module effects are inline service calls or absent

---

## Dependency matrix (expected vs actual)

Legend: **Y** = wired and works · **P** = partial · **N** = not wired · **B** = broken / incorrect

| From → To | Expected link | Actual | Notes |
|-----------|---------------|--------|-------|
| CRM → Sales | Won deal → sale | **N** | CRM is org JSON file only |
| CRM → Invoices | Deal/customer → invoice | **N** | No conversion API |
| CRM → Accounts | Pipeline → AR/revenue | **N** | No GL / AR write |
| Inventory → Sales | Product/stock source | **Y** | `create_sale` reads product + stock |
| Inventory → Invoices | Line products / stock | **P** | `product_id` stored; no stock check/decrement |
| Inventory → Restaurant | Menu ↔ SKU link | **B** | Link field exists; settlement uses wrong id |
| Sales → Inventory | Stock −qty | **Y**/P0 edge | Decrements; non-atomic vs sale row |
| Sales → Accounts | Cash/COGS journals | **B** | `_gl_after_sale` exists; API never injects `AccountsService` |
| Sales → Reports | Revenue in report families | **P** | Read-on-generate; no push; GL-based P&L misses API sales |
| Invoices → Accounts | Confirm/paid → AR/cash GL | **N** | Status flip only |
| Invoices → Reports | Outstanding / revenue | **P** | Client AR aggregates invoices; includes Draft |
| Expenses → Accounts | Expense journals | **N** | `ExpenseRow` only |
| Expenses → Reports | Expense family | **P** | Snapshot on generate |
| HR → Reports | Payroll / headcount | **P** | Predictor uses salaries; payroll ≠ GL |
| Documents → modules | Shared attachments | **P** | Staff docs vs Accounts `DocumentRow` silos |
| Settings → app | Branding/profile/logo | **P** | Restaurant sync if food type; invoice PDF API skips branding |
| Users → Permissions | ROLE_ACCESS | **Y** | `/me` + `can_access` |
| Permissions → Nav | Module filter | **Y** | `AppLayout` + fail-closed `canAccess` |
| Permissions → APIs | `require_module` | **Y** | Router deps + `@guarded_service` |
| Tenants → all writes | Org scoping | **Y**/P | `_org_id` + RLS extras; invoice product org not validated |

---

## Service wiring (FastAPI `deps.py`)

| Factory | Constructs | Missing injection |
|---------|------------|-------------------|
| `get_sales_service` | `SalesService(InventoryService, auth)` | `accounts=` → **no GL** |
| `get_finance_service` | Sales + Expenses + HR | Accounts not needed for summary |
| `get_accounts_service` | `AccountsService(auth)` alone | No `set_finance_service` → P&L may use GL-only fallback |
| `get_invoice_service` | `InvoiceService(auth)` | No inventory / accounts |
| `get_restaurant_service` | Sales + Invoices + Inventory | Sales still without accounts |

Flet desktop historically wires `SalesService(..., accounts=...)`. React/API path does not.

---

## Data stores by module

| Module | Primary store | Cross-module writes? |
|--------|---------------|----------------------|
| CRM | `uploads/crm_org_{id}.json` | No |
| Restaurant | `uploads/restaurant_ops_org_{id}.json` | Attempts sales/invoices |
| Inventory | `ProductRow` (+ transfers) | Read by sales |
| Sales | `SaleRow` | Stock via InventoryService |
| Invoices | `InvoiceRow` / lines | PDF → Accounts `DocumentRow` |
| Expenses | `ExpenseRow` | Limits only |
| Accounts | CoA, journals, bills, bank | Manual journals |
| HR | Employees, payroll, leave… | Predictor reads salaries |
| Documents | `StaffDocumentRow` | Separate from Accounts docs |
| Settings | Org settings / branding | Restaurant JSON patch |
| Users | Members + ROLE_ACCESS | Auth context |

---

## Permission → surface map

| Control | Location |
|---------|----------|
| Role → modules | `models.ROLE_ACCESS` |
| API gate | `require_module(...)` on routers |
| Service gate | `@guarded_service("module")` |
| Nav | `AppLayout` filters by `allowedModules` |
| Deep links | `ProtectedRoute` `PATH_MODULE` |
| Restaurant sub-actions | Frontend-only (`restaurantPerms`) |

---

## Tenant isolation boundaries

| Boundary | Mechanism | Gap |
|----------|-----------|-----|
| JWT org | `organization_id` on token / session | — |
| Service writes | `_org_id(auth)` filters | Invoice line `product_id` not org-checked |
| CRM / Restaurant files | Path includes `org_id` | — |
| Postgres RLS | Migrate extras | SQLite = app filters only |
| Cross-org transfers | Explicit transfer approve | Intentional exception |
