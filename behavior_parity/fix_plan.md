# Behavior Parity — Fix Plan

**Date:** 2026-07-10  
**Goal:** React/FastAPI behaves like Flet. No UI redesign / modernization / workflow simplification.

---

## P0 — Incorrect business results (implement first)

| ID | Fix | Primary files |
|----|-----|----------------|
| DIFF-INVCE-01 | Resolve catalog price when `unit_price` omitted on add_line | `backend/app/api/v1/invoices.py`, `InvoiceService.add_line` |
| DIFF-INV-01 | Pass `stock=` and `min_stock=` correctly on product update | `backend/app/api/v1/inventory.py` |
| DIFF-EXP-01 | Pass `created_by`, `user_role`, currency into `add_expense` | `backend/app/api/v1/expenses.py` |
| DIFF-SALES-01 | Pass `UserManagementService` into `create_sale` for discount allowance | `backend/app/api/v1/sales.py`, `deps.py` |
| DIFF-INVCE-02 | Default VAT from workspace profile (16), not hardcoded 18 | `InvoicesPage.tsx`, profile/settings fetch |
| DIFF-REST-01 | `approve_settlement` mirrors Flet: invoice sync + confirm + paid | `services/restaurant_service.py` |
| DIFF-REST-02 | Add Post Sale / Complete & post sale API + Restaurant UI actions | `restaurant_service.py`, `restaurant.py` API, `RestaurantPage.tsx` |
| DIFF-CRM-01 | CRM stages use `new` not `lead` | `CrmPage.tsx`, CRM API default |
| DIFF-ACC-01 | Accounts Reports tab: P&L + Balance Sheet panels | `AccountsPage.tsx` |
| DIFF-ACC-02 | Interactive Required Profit Predictor on Accounts Reports | `AccountsPage.tsx` |
| DIFF-HR-01 | Gate HR claim approve/reject to admin/manager/accountant | `HrPage.tsx` (+ API if needed) |
| DIFF-DASH-01 | Align Dashboard top KPIs with Flet semantics | `DashboardPage.tsx` |
| DIFF-RPT-01 | Expand report families/filters toward Flet settings reports (minimum: families + filters Flet exposes that API can serve) | `ReportsPage.tsx`, `reports.py`, `reporting.py` |

## P1 — Missing workflow / information sharing

| ID | Fix | Primary files |
|----|-----|----------------|
| DIFF-SALES-02 | Gate cashier desk by role | `SalesPage.tsx` |
| DIFF-SALES-03 | Surface sale errors; show profit column | `SalesPage.tsx` |
| DIFF-INV-02 | Transfer product picker uses full product list | `InventoryPage.tsx` |
| DIFF-INVCE-03/04 | Create fields + line price/description | `InvoicesPage.tsx`, invoices API |
| DIFF-INVCE-05 | Auto PDF on confirm/paid | `InvoicesPage.tsx` / service |
| DIFF-ACC-03 | Dept scope lock for non-admin | `AccountsPage.tsx` / API |
| DIFF-HR-02/03 | Claim categories + receipt; recruitment `new` + stages | `HrPage.tsx` |
| DIFF-DOC-01 | Default Send-To from claim routing | `DocumentsPage.tsx` |
| DIFF-REST-03 | Auto-create inventory product fallback on post/settle | `restaurant_service.py` |
| DIFF-REST-04 | Remove waiter `floor` perm | `restaurantPerms.ts` |
| DIFF-CRM-02 | contact_id, activity due/done, richer export where feasible | `CrmPage.tsx`, `crm.py` |
| DIFF-DASH-02 | Top products (+ pulse links if data available) | `DashboardPage.tsx`, dashboard API |
| DIFF-NAV-02 | While loading, don’t blank; after load fail-closed | `authStore.ts` / `AppLayout` |
| DIFF-RPT-02 / SET-01 | Manager/Settings entry to full reports surface | `ManagerPage.tsx`, `ReportsPage.tsx` |

## P2 / P3 — Defer unless trivial while touching files

UX chrome, branding shell, fuzzy biz-type, cosmetic columns — do not redesign; only fix if adjacent to P0/P1 work.

---

## Implementation order

1. API correctness (invoice price, inventory update, expenses limits, sales user_service)  
2. Restaurant settlement + post-sale parity  
3. CRM stages + HR claim gate + invoice VAT default  
4. Accounts P&L/BS + predictor  
5. Dashboard KPI parity + Reports expansion (best-effort against existing reporting service)  
6. Remaining P1 UI field/workflow gaps  

## Acceptance

For each P0/P1 ID: Flet workflow and React/API workflow produce the same business state (stock, journals, statuses, permissions, calculations).
