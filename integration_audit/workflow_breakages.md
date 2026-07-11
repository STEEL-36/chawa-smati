# Workflow Breakages — Integration Audit

**Date:** 2026-07-10  
**Method:** Code-path verification (services, deps, API, frontend invalidation)  
**No fixes applied**

For each workflow: trigger → expected → actual → gaps (checklist 1–10).

---

## WB-01 · Record sale (React / API)

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | `POST /sales` → `SalesService.create_sale` |
| 2 | Expected | Stock −qty; SaleRow; GL cash/COGS; dashboard/reports refresh |
| 3 | Actual | Stock −qty; SaleRow; `_gl_after_sale` no-ops (`_acc is None`); UI refreshes sales only |
| 4 | Missing updates | GL journals; inventory/dashboard/accounts query refresh |
| 5 | Broken refs | — |
| 6 | Missing listeners/hooks | No post-sale event; deps omit AccountsService |
| 7 | Missing API calls | None required if deps wired |
| 8 | Missing DB updates | JournalEntry / lines |
| 9 | Missing cache invalidations | `inventory`, `accounts`, `dashboard`, `reports` |
| 10 | Missing real-time refreshes | Other open tabs stay stale |

**Severity:** **P0** (ledger incorrect for all API sales)

---

## WB-02 · Inventory “set stock” from UI

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | `PATCH /inventory/products/{id}/stock?stock=N` |
| 2 | Expected | Absolute on-hand = N |
| 3 | Actual | `update_stock(pid, delta=N)` → `stock = stock + N` |
| 4–8 | Gaps | Wrong DB value; no absolute setter used by API |
| 9–10 | Refresh | Inventory list may show wrong number after “success” |

**Severity:** **P0** (incorrect stock / inventory valuation)

---

## WB-03 · Restaurant settlement approve

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | `POST .../settlement-tickets/{id}/approve` → `approve_settlement` |
| 2 | Expected | Sale per line using linked inventory SKU; stock down; optional GL; fail if stock insufficient |
| 3 | Actual | `create_sale(tk.product_id)` where `product_id` is menu/ticket item id; `inventory_product_id` unused; `ValueError` swallowed; ticket still approved |
| 4 | Missing updates | Correct stock; reliable SaleRow; GL |
| 5 | Broken refs | Ticket `product_id` ≠ inventory product id |
| 6 | Missing hooks | No resolve step like Flet `_resolve_inventory_product_id` |
| 7–8 | Missing API/DB | Correct sale/stock when link exists |
| 9–10 | Refresh | Sales/inventory may not update; settlement shows approved anyway |

**Severity:** **P0** (phantom approvals; wrong or zero stock movement)

---

## WB-04 · Invoice confirm / mark paid

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | `POST /invoices/{id}/confirm`, `/paid` |
| 2 | Expected | AR/revenue/VAT journals; stock for product lines; AR aging; reports |
| 3 | Actual | Status string change only |
| 4 | Missing updates | GL; inventory; server AR |
| 5 | Broken refs | Line `product_id` not validated to org product |
| 6–8 | Missing | No confirm→GL/stock service path |
| 9 | Invalidations | Only `invoices` |
| 10 | Refresh | Accounts Owe & Owed / P&L stale until remount |

**Severity:** **P0** (financial statements omit invoice revenue/AR) · **P1** stock

---

## WB-05 · Restaurant close table

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | Close table → invoice confirm + paid path |
| 2 | Expected | Same as sale+invoice: stock, sales, GL |
| 3 | Actual | Invoice paid; no sales loop; no stock; no GL |
| 4–8 | Gaps | Dual path vs settlement (inconsistent revenue model) |
| 9–10 | Refresh | Invoices only |

**Severity:** **P0/P1** (revenue in invoices, inventory untouched)

---

## WB-06 · CRM won deal / customer

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | Opportunity stage / contact create |
| 2 | Expected | Optional sale/invoice/customer master |
| 3 | Actual | JSON file update only |
| 4–10 | Gaps | No conversion API, no DB customer entity shared with invoices, no reports family |

**Severity:** **P1**

---

## WB-07 · Add expense

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | `POST /expenses` |
| 2 | Expected | ExpenseRow + expense journal + P&L |
| 3 | Actual | ExpenseRow (+ limit check); dashboard reads on demand |
| 4 | Missing | GL; Accounts P&L if finance not bound |
| 9 | Invalidations | `expenses` only — not dashboard/accounts/reports |

**Severity:** **P1** (sync) · **P2** (refresh)

---

## WB-08 · HR payroll run

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | Create payroll / payslips |
| 2 | Expected | Expense and/or payroll GL; reports; predictor alignment |
| 3 | Actual | Payroll + payslip rows; predictor uses **roster salaries**, not runs |
| 4–8 | Gaps | No expense/journal; predictor mismatch |
| 9–10 | `hr` only |

**Severity:** **P1**

---

## WB-09 · Invoice PDF / branding

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | Export PDF; Settings branding/logo |
| 2 | Expected | PDF uses org branding/logo; docs visible where expected |
| 3 | Actual | API `export_pdf_async(id)` without branding kwargs; PDF → Accounts `DocumentRow` not Staff Documents |
| 4–10 | Gaps | Branding load; cross-module doc visibility; settings invalidate narrow |

**Severity:** **P1** (branding) · **P2** (doc silo / refresh)

---

## WB-10 · Accounts Owe & Owed (client AR)

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | `fetchOweOwedSummary` |
| 2 | Expected | Confirmed unpaid AR from subledger |
| 3 | Actual | Client aggregates invoices where status ∉ {paid, cancelled} → **includes Draft** |
| 4–5 | Broken business meaning of AR |
| 6–8 | No server AR API |
| 9–10 | Not invalidated on invoice confirm |

**Severity:** **P0** (incorrect AR totals) · **P1** architecture

---

## WB-11 · Sale stock + row atomicity

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | `create_sale` after stock check |
| 2 | Expected | Single transaction |
| 3 | Actual | `update_stock` commits; then new session inserts sale |
| 4–8 | Crash window → stock down, no sale (and no GL) |

**Severity:** **P0**

---

## WB-12 · Permissions / reports access

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | Navigate `/app/reports`; role change |
| 2 | Expected | Module access matches ROLE_ACCESS; session refresh |
| 3 | Actual | Reports gated as `manager`; accountants may use accounts APIs but not reports UI; role change needs `loadMe` |
| 9–10 | Stale `allowedModules` until remount |

**Severity:** **P2**

---

## WB-13 · Documents across modules

| # | Item | Finding |
|---|------|---------|
| 1 | Trigger | Staff upload vs invoice PDF |
| 2 | Expected | Authorized modules see relevant docs |
| 3 | Actual | Two tables/APIs; no bridge |
| 4–10 | Missing shared index / listeners |

**Severity:** **P1** (integration) · **P2** (UX refresh)

---

## Summary count

| Severity | Workflows |
|----------|-----------|
| P0 | WB-01, WB-02, WB-03, WB-04 (GL), WB-05, WB-10, WB-11 |
| P1 | WB-06, WB-07, WB-08, WB-09, WB-13, WB-04 stock |
| P2 | WB-12, refresh items across WB-01/04/07/08 |
| P3 | Labeling / theme accent (see missing_integrations) |
