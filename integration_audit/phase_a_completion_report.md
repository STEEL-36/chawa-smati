# Phase A Completion Report

**Date:** 2026-07-10  
**Scope:** P0 ERP data integrity only (from `integration_audit/fix_plan.md`)  
**UI:** Unchanged (no redesign / colors / layouts / nav)

---

## Fixes delivered

| ID | Fix | Status |
|----|-----|--------|
| A1 | Inject `AccountsService` into API `SalesService` / restaurant / finance / invoices | **Done** |
| A2 | Stock PATCH = absolute `set_stock` | **Done** |
| A3 | Settlement resolves `inventory_product_id`; fails closed on missing link | **Done** |
| A4 | Invoice confirm → AR journal; paid → cash/AR clear | **Done** |
| A5 | Client AR includes only `Confirmed` (excludes Draft) | **Done** |
| A6 | Sale stock + SaleRow in one DB session | **Done** |
| A7 | Close table posts inventory-backed sales before invoice confirm/paid | **Done** |

---

## Implementation notes

### Sales → Accounts (A1)
- `backend/app/deps.py`: `get_sales_service`, `get_finance_service`, `get_restaurant_service`, `get_invoice_service` now construct `AccountsService(auth)` and pass `accounts=` into sales/invoices.
- Existing `SalesService._gl_after_sale` → `post_sale_journal` (codes 1000/1200/4000/5000) now runs on API sales.

### Inventory stock (A2)
- Added `InventoryService.set_stock(pid, absolute_qty)`.
- `PATCH /inventory/products/{id}/stock?stock=N` calls `set_stock` (API contract preserved: `stock` query param = target on-hand).

### Restaurant settlement (A3 + A7)
- `_resolve_inventory_product_id` looks up menu `served_items` / `menu_items` for `inventory_product_id`.
- `approve_settlement` raises `ValueError("Settlement blocked: …")` if any line lacks a link or sale fails.
- `close_table` posts sales the same way before invoice confirm/paid (avoids invoice-only revenue with no stock move).

### Invoice GL (A4)
- `InvoiceService(auth, accounts=…)` after confirm/paid calls:
  - `post_invoice_confirm_journal` → Dr 1100 AR, Cr 4000 Sales, Cr 2100 VAT
  - `post_invoice_paid_journal` → Dr 1000 Cash, Cr 1100 AR

### AR filter (A5)
- `frontend/src/services/accounts.ts` `fetchOweOwedSummary`: receivables = status **Confirmed** only.

### Atomic sale (A6)
- `create_sale` decrements `ProductRow.stock` and inserts `SaleRow` in the same `get_session()` / commit; journal posts after successful commit.

---

## Tests

| File | Cases |
|------|-------|
| `tests/test_phase_a_integrity.py` | API sale → journal + stock; atomic sale service; stock absolute set/increase/decrease; settlement require link + SKU decrement; invoice confirm/paid journals; AR draft exclusion |

**Full suite:** `58 passed`, coverage **69.22%** (≥69% gate)

---

## Explicitly not done (P1/P2)

See `phase_a_results.md` remaining lists — CRM convert, expense/payroll GL, React Query broadening, etc.
