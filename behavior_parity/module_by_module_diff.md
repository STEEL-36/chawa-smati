# Behavior Parity — Module-by-Module Diff

**Date:** 2026-07-10  
**Source of truth:** Flet / Python (`ui/`, `services/`)  
**Target:** React + FastAPI (`frontend/`, `backend/`)  
**Rule:** Passing tests do not imply behavioral parity.

Categories: **A** Missing information · **B** Missing updates · **C** Missing calculations · **D** Missing business rules · **E** Missing refreshes · **F** Missing permissions · **G** Missing workflow steps · **H** Different results · **I** Different UX · **J** Different navigation

---

## Dashboard

### DIFF-DASH-01 (A/H) — Top KPI semantics by view mode
- **Module:** Dashboard  
- **Flet behavior:** Top row always Net margin, Avg order, Stock health, Sales count, Expenses count; finance snapshot (Revenue/Expenses/Net/Margin) below. View mode only changes chrome.  
- **React behavior:** Default grid is Revenue/Expenses/Net/Margin; Classic adds avg/stock; Speedometer/modern omit Flet top metrics.  
- **Business impact:** Operators see different headline health signals.  
- **Severity:** P0  
- **Exact files:** `ui/main_views.py` (`build_dashboard`); `frontend/src/pages/DashboardPage.tsx`; `backend/app/api/v1/dashboard.py`

### DIFF-DASH-02 (A) — Top products + Business Pulse missing
- **Module:** Dashboard  
- **Flet behavior:** Top products (5) + Business Pulse with navigate actions.  
- **React behavior:** Recent activity + low stock + quick links only.  
- **Business impact:** Missing ranking and remediation shortcuts.  
- **Severity:** P1  
- **Exact files:** `ui/main_views.py`; `DashboardPage.tsx`

### DIFF-DASH-03 (A) — Predictor on Dashboard (React-only placement)
- **Module:** Dashboard / Accounts  
- **Flet behavior:** Required-profit predictor lives under Accounts → Reports (interactive).  
- **React behavior:** Predictor on Dashboard; Accounts only links out.  
- **Business impact:** Accounts workflow broken for planners staying in module.  
- **Severity:** P0 (Accounts missing interactive predictor) / P1 (Dashboard placement)  
- **Exact files:** `ui/accounts_view.py`; `AccountsPage.tsx`; `DashboardPage.tsx`

---

## Sales

### DIFF-SALES-01 (D) — Discount allowance ignored
- **Module:** Sales  
- **Flet behavior:** `create_sale(..., user_service=user_svc)` auto-approves within user discount %.  
- **React behavior:** API never passes `user_service`; every under-list price becomes a discount request.  
- **Business impact:** Staff with configured allowance cannot sell at allowed discount.  
- **Severity:** P0  
- **Exact files:** `ui/main_views.py`; `services/services.py` `SalesService.create_sale`; `backend/app/api/v1/sales.py`; `SalesPage.tsx`

### DIFF-SALES-02 (F) — Cashier desk role gate
- **Module:** Sales  
- **Flet behavior:** Cashier desk only for `restaurant_cashier|admin|manager` + restaurant biz.  
- **React behavior:** Any restaurant-biz user sees cashier desk.  
- **Business impact:** Non-cashiers can approve settlements.  
- **Severity:** P1  
- **Exact files:** `ui/main_views.py`; `SalesPage.tsx`

### DIFF-SALES-03 (A/I) — History profit + stock hint
- **Module:** Sales  
- **Flet behavior:** Profit column; live stock/cost hint before sell; success shows revenue+profit.  
- **React behavior:** No profit column; no stock hint; silent create errors.  
- **Business impact:** Weaker cashier feedback.  
- **Severity:** P1 (errors) / P2 (profit/hint)  
- **Exact files:** `ui/main_views.py`; `SalesPage.tsx`

---

## Inventory

### DIFF-INV-01 (H/D) — Update product maps min_stock → stock
- **Module:** Inventory  
- **Flet behavior:** `update_product(..., stock=..., min_stock=...)` keywords.  
- **React behavior:** `PUT` passes `body.min_stock` as 5th positional arg → service `stock`.  
- **Business impact:** Editing product sets on-hand stock to min_stock value.  
- **Severity:** P0  
- **Exact files:** `backend/app/api/v1/inventory.py`; `services/services.py` `update_product`; `InventoryPage.tsx`

### DIFF-INV-02 (G) — Transfer product list page-scoped
- **Module:** Inventory  
- **Flet behavior:** Transfer dropdown from `get_all()`.  
- **React behavior:** Only current products page (25).  
- **Business impact:** Products beyond page 1 cannot be transferred.  
- **Severity:** P1  
- **Exact files:** `ui/main_views.py`; `InventoryPage.tsx`

---

## Expenses

### DIFF-EXP-01 (D) — Expense limits never enforced
- **Module:** Expenses  
- **Flet behavior:** Passes `created_by`, `user_role`, currency into `add_expense` → `check_limit`.  
- **React behavior:** API calls `add_expense(title, amount, category)` only.  
- **Business impact:** Configured limits bypassed.  
- **Severity:** P0  
- **Exact files:** `ui/main_views.py`; `ExpenseService.add_expense`; `backend/app/api/v1/expenses.py`

---

## Invoices

### DIFF-INVCE-01 (H/C) — Line unit_price forced to 0
- **Module:** Invoices  
- **Flet behavior:** Blank rate → catalog product price.  
- **React behavior:** Omitted `unit_price` → API uses `0.0`.  
- **Business impact:** Subtotal/VAT/AR journals wrong (often zero).  
- **Severity:** P0  
- **Exact files:** `ui/invoice_view.py`; `backend/app/api/v1/invoices.py`; `InvoiceService.add_line`; `InvoicesPage.tsx`

### DIFF-INVCE-02 (H) — Default VAT 18% vs workspace ~16%
- **Module:** Invoices  
- **Flet behavior:** Workspace `vat_percent` (model default 16).  
- **React behavior:** Hardcoded `"18"`.  
- **Business impact:** Wrong tax unless manually edited.  
- **Severity:** P0  
- **Exact files:** `ui/invoice_view.py`; `models/models.py`; `InvoicesPage.tsx`

### DIFF-INVCE-03 (A/G) — Create fields + require line before create
- **Module:** Invoices  
- **Flet behavior:** Email/address/due/notes; requires ≥1 draft line before create.  
- **React behavior:** Customer + VAT/discount only; empty drafts allowed.  
- **Business impact:** Missing billing metadata; empty drafts.  
- **Severity:** P1  
- **Exact files:** `ui/invoice_view.py`; `InvoicesPage.tsx`; `backend/app/api/v1/invoices.py`

### DIFF-INVCE-04 (A) — Line description / price override
- **Module:** Invoices  
- **Flet behavior:** Qty/price/description editable.  
- **React behavior:** Product + qty only.  
- **Business impact:** Cannot annotate or override rate.  
- **Severity:** P1  
- **Exact files:** `ui/invoice_view.py`; `InvoicesPage.tsx`

### DIFF-INVCE-05 (B) — Auto PDF on confirm/paid
- **Module:** Invoices  
- **Flet behavior:** Auto-exports PDF on confirm/paid.  
- **React behavior:** Manual export only.  
- **Business impact:** Documents trail weaker.  
- **Severity:** P1  
- **Exact files:** `ui/invoice_view.py`; `InvoicesPage.tsx`; `InvoiceService`

---

## Accounts

### DIFF-ACC-01 (A/C) — Reports tab missing P&L + Balance Sheet panels
- **Module:** Accounts  
- **Flet behavior:** Full P&L + BS with balance check on Reports tab.  
- **React behavior:** No statement panels; speedometers only.  
- **Business impact:** Cannot close books from Accounts like Flet.  
- **Severity:** P0  
- **Exact files:** `ui/accounts_view.py`; `AccountsPage.tsx`

### DIFF-ACC-02 (G) — Interactive Required Profit Predictor missing
- **Module:** Accounts  
- **Flet behavior:** Editable required expenses + safety buffer %; live recalc.  
- **React behavior:** Link to dashboard only.  
- **Business impact:** Planning workflow broken in-module.  
- **Severity:** P0  
- **Exact files:** `ui/accounts_view.py`; `AccountsPage.tsx`

### DIFF-ACC-03 (F) — Dept report scope lock
- **Module:** Accounts  
- **Flet behavior:** Non-admin forced to own dept.  
- **React behavior:** “All departments” always choosable.  
- **Business impact:** Over-scoped exports if API doesn’t enforce.  
- **Severity:** P1  
- **Exact files:** `ui/accounts_view.py`; `AccountsPage.tsx`; `services/department_reports.py`

---

## HR

### DIFF-HR-01 (F) — Claim approve/reject not role-gated in UI
- **Module:** HR  
- **Flet behavior:** Approve only if role in admin/manager/accountant.  
- **React behavior:** Buttons for any user on draft claims.  
- **Business impact:** Unauthorized approval attempts; UX lies.  
- **Severity:** P0  
- **Exact files:** `ui/hr_view.py`; `HrPage.tsx`; HR API

### DIFF-HR-02 (A/D) — Claim categories + receipt note
- **Module:** HR  
- **Flet behavior:** Transport/Meals/Accommodation/Supplies/Other + receipt note.  
- **React behavior:** Default `"general"`; no category/receipt on form.  
- **Business impact:** Miscategorized claims; lost receipt context.  
- **Severity:** P1  
- **Exact files:** `ui/hr_view.py`; `HrPage.tsx`

### DIFF-HR-03 (D/H) — Recruitment stages `new` vs `applied`
- **Module:** HR  
- **Flet behavior:** Stages start at `new` + Kanban.  
- **React behavior:** Stages start at `applied`; dropdown only.  
- **Business impact:** Pipeline vocabulary / boards diverge.  
- **Severity:** P1  
- **Exact files:** `ui/hr_view.py`; `HrPage.tsx`

---

## Documents

### DIFF-DOC-01 (D) — Send-To default ignores claim routing
- **Module:** Documents  
- **Flet behavior:** Default recipient from `ClaimRoutingService.get_routing(role)`.  
- **React behavior:** Hard-coded `manager`.  
- **Business impact:** Docs mis-routed vs org policy.  
- **Severity:** P1  
- **Exact files:** `ui/documents_view.py`; `DocumentsPage.tsx`; `settings` routing API

---

## Claims

### DIFF-CLM-01 — Self-service submit
- **Module:** Claims  
- **Flet / React:** Largely aligned (employee bootstrap for admin).  
- **Severity:** — (P3 UX dialog vs inline only)  
- **Exact files:** `ui/claims_view.py`; `ClaimsPage.tsx`

---

## Restaurant

### DIFF-REST-01 (G/D) — Settlement approve missing invoice closeout
- **Module:** Restaurant  
- **Flet behavior:** Approve posts sales, syncs invoice, confirm + mark paid, clears tickets.  
- **React/API `approve_settlement`:** Posts sales only; no invoice confirm/paid.  
- **Business impact:** AR/cash not settled on cashier approve.  
- **Severity:** P0  
- **Exact files:** `ui/restaurant_view.py` / `ui/main_views.py`; `services/restaurant_service.py`; `RestaurantPage.tsx`; `SalesPage.tsx`

### DIFF-REST-02 (G) — Kitchen “Post Sale” / QR “Complete & post sale” missing
- **Module:** Restaurant  
- **Flet behavior:** Explicit Post Sale on KOT; Complete & post sale on QR orders.  
- **React behavior:** Status changes only.  
- **Business impact:** Stock/sales not posted until settlement/close.  
- **Severity:** P0  
- **Exact files:** `ui/restaurant_view.py`; `RestaurantPage.tsx`; `restaurant_service.py`; `backend/app/api/v1/restaurant.py`

### DIFF-REST-03 (D) — Unlinked menu auto-create product fallback
- **Module:** Restaurant  
- **Flet behavior:** Can auto-create inventory product when posting sale.  
- **React/API:** Fail-closed without `inventory_product_id`.  
- **Business impact:** Settlement blocked vs Flet fallback.  
- **Severity:** P1  
- **Exact files:** `ui/main_views.py` / `restaurant_view.py`; `restaurant_service.py`

### DIFF-REST-04 (F) — Waiter has `floor` in React
- **Module:** Restaurant  
- **Flet behavior:** Waiter: `qr_orders`, `tables` only.  
- **React behavior:** Also `floor`.  
- **Business impact:** Waiters can edit floor map.  
- **Severity:** P2 (listed; fix with P1 perm matrix)  
- **Exact files:** `ui/restaurant_view.py`; `frontend/src/utils/restaurantPerms.ts`

---

## CRM

### DIFF-CRM-01 (H/D) — Stage vocabulary `lead` vs `new`
- **Module:** CRM  
- **Flet behavior:** Stages: `new`, qualified, proposal, negotiation, won, lost.  
- **React behavior:** Uses `lead` instead of `new`.  
- **Business impact:** Pipeline buckets diverge; Flet data mis-bucketed.  
- **Severity:** P0  
- **Exact files:** `ui/crm_view.py`; `CrmPage.tsx`; `backend/app/api/v1/crm.py`

### DIFF-CRM-02 (A/G) — Opp contact_id, activity due/done, exports
- **Module:** CRM  
- **Flet behavior:** Opp linked by `contact_id`; activities have due_date + mark done; rich exports/presets.  
- **React behavior:** Free-text contact; no due/done; thin client CSV.  
- **Business impact:** CRM workflow incomplete.  
- **Severity:** P1  
- **Exact files:** `ui/crm_view.py`; `CrmPage.tsx`; `crm.ts`

---

## Settings

### DIFF-SET-01 (J) — Reports entrypoint not in Settings tabs
- **Module:** Settings / Reports  
- **Flet behavior:** Rich reports in settings (`show_reports`); Manager embeds.  
- **React behavior:** Thin `/app/reports` only.  
- **Business impact:** See Reports P0.  
- **Severity:** P1 (entrypoint)  
- **Exact files:** `ui/settings_view.py`; `SettingsPage.tsx`; `ReportsPage.tsx`

---

## Users

### DIFF-USR-01 (A) — Discount % editor (React extra vs Flet Staff Accounts)
- **Module:** Users  
- **Flet behavior:** Staff Accounts does not edit discount % on row (service-backed elsewhere).  
- **React behavior:** Inline Discount % editor.  
- **Business impact:** React-only capability (keep — supports Sales P0 allowance).  
- **Severity:** P3 (intentional keep for Sales parity)  
- **Exact files:** `ui/users_view.py`; `UsersPage.tsx`

---

## Reports

### DIFF-RPT-01 (A/G) — Business report engine hollowed out
- **Module:** Reports  
- **Flet behavior:** Families Executive / Sales&Expense / Finance / Inventory / HR / Documents; range/dept; excel/word/ppt/csv/json.  
- **React behavior:** Four families sales/inventory/expenses/finance; csv/xlsx/pdf only.  
- **Business impact:** Managers lose ops/compliance report surface.  
- **Severity:** P0  
- **Exact files:** `ui/settings_view.py` `show_reports`; `ReportsPage.tsx`; `backend/app/api/v1/reports.py`; `services/reporting.py`

### DIFF-RPT-02 (J) — Manager embeds thin link vs full panel
- **Module:** Reports / Manager  
- **Flet behavior:** Manager embeds full settings reports.  
- **React behavior:** Link to slim ReportsPage.  
- **Business impact:** Extra nav + feature loss.  
- **Severity:** P1  
- **Exact files:** `ui/manager_view.py`; `ManagerPage.tsx`

---

## Navigation / Permissions

### DIFF-NAV-01 (J/F) — Restaurant nav exception
- **Module:** Navigation  
- **Flet behavior:** Restaurant nav inserted for restaurant biz even if not in ROLE_ACCESS (content still gated).  
- **React behavior:** Only if `canAccess("restaurant")` + biz type.  
- **Business impact:** Stricter than Flet (fewer dead links). Keep React stricter unless Flet dead-nav required.  
- **Severity:** P2 (document; prefer React fail-closed)  
- **Exact files:** `main.py`; `AppLayout.tsx`; `ProtectedRoute.tsx`

### DIFF-NAV-02 (F) — Empty allowedModules
- **Module:** Navigation  
- **Flet behavior:** Unknown role → dashboard+settings.  
- **React behavior:** Fail-closed empty.  
- **Business impact:** Brief blank shell on load.  
- **Severity:** P1  
- **Exact files:** `models/models.py`; `authStore.ts`
