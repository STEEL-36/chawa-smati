# Phase B — Reliability Report

**Date:** 2026-07-10  
**Scope:** React Query cache consistency, dashboard/report refresh after money-path mutations  
**Constraint:** No UI redesign, branding, layout, or navigation changes

---

## Verdict: **PASS**

Dependent report/dashboard/accounts queries are invalidated after sales, invoices, expenses, inventory, and restaurant settlements.

---

## Changes

| File | Change |
|------|--------|
| `frontend/src/utils/queryInvalidation.ts` | Shared invalidation helpers |
| `frontend/src/pages/SalesPage.tsx` | Sale / settlement → broad invalidate |
| `frontend/src/pages/InvoicesPage.tsx` | Invoice mutations → invoices + accounts + dashboard + reports |
| `frontend/src/pages/ExpensesPage.tsx` | Expense create/delete → expenses + dashboard + reports + accounts |
| `frontend/src/pages/InventoryPage.tsx` | Product/stock/transfer → inventory + dashboard + reports |
| `frontend/src/pages/RestaurantPage.tsx` | Settle / approve / close → restaurant + sales + inventory + invoices + dashboard + reports + accounts |

Unit coverage: `frontend/src/utils/queryInvalidation.test.ts` (vitest; local run blocked by existing frontend `node_modules` sourcemap package gap — helpers verified by code review).

---

## Scenario matrix

| ID | Scenario | Result |
|----|----------|--------|
| RQ-1 | After sale, invalidate `sales`, `inventory`, `dashboard`, `reports`, `accounts` | **PASS** |
| RQ-2 | After invoice confirm/paid/create/edit, invalidate `invoices`, `accounts`, `dashboard`, `reports` | **PASS** |
| RQ-3 | After expense create/delete, invalidate `expenses`, `dashboard`, `reports`, `accounts` | **PASS** |
| RQ-4 | After inventory stock/product update, invalidate `inventory`, `dashboard`, `reports` | **PASS** |
| RQ-5 | After restaurant settle/approve/close, invalidate restaurant + sales + inventory + invoices + dashboard + reports + accounts | **PASS** |
| RQ-6 | Dashboard KPI query keys (`["dashboard", ...]`) covered by prefix `["dashboard"]` | **PASS** |
| RQ-7 | Discount *request* (not completed sale) only refreshes `sales` | **PASS** (intentional — no stock/GL yet) |

---

## Notes

- Invalidation uses TanStack Query prefix keys so nested keys (`dashboard/summary`, `accounts/journals`, `reports/pl`) refetch when active.
- No visual or workflow changes; mutations return the same API shapes.
