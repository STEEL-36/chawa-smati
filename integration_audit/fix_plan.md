# Fix Plan — Integration Audit

**Date:** 2026-07-10  
**Status:** Plan only — **do not implement in this audit**  
**Source:** `workflow_breakages.md`, `missing_integrations.md`, `module_dependencies.md`

---

## Priority definitions

| Class | Meaning | Ship rule |
|-------|---------|-----------|
| **P0** | Data loss or incorrect business data (stock, money, ledger, AR) | Block production money workflows until fixed |
| **P1** | Missing cross-module synchronization | Required for “integrated ERP” claim |
| **P2** | Missing refresh / stale UI / soft access gaps | Fix in same release train as P1 where cheap |
| **P3** | Cosmetic / docs | Backlog |

---

## Phase A — P0 (correctness)

| ID | Issue | Proposed fix (outline) | Primary files |
|----|-------|------------------------|---------------|
| A1 | API sales never post GL | Inject `AccountsService(auth)` into `SalesService` in `get_sales_service` and `get_restaurant_service` (and finance sales instance) | `backend/app/deps.py` |
| A2 | Stock PATCH treats absolute as delta | Add `set_stock` or change API to pass `N - current` / dedicated absolute endpoint; align `inventory.ts` | `inventory.py`, `services.py`, `inventory.ts` |
| A3 | Restaurant settlement wrong product id | Resolve `inventory_product_id` from served/menu item (mirror Flet); do not approve if required sale fails | `restaurant_service.py`, public order payload |
| A4 | Invoice confirm/paid no GL | Implement confirm→AR/revenue/VAT and paid→cash clearing (or explicitly disable AR claims until done) | `InvoiceService`, `AccountsService` |
| A5 | Client AR includes Draft | Exclude Draft (and ideally only Confirmed) in `fetchOweOwedSummary`; prefer server endpoint | `accounts.ts` (+ optional API) |
| A6 | Sale stock+row non-atomic | Single session/transaction for decrement + SaleRow (+ journal) | `SalesService.create_sale` |
| A7 | Close table vs settlement inconsistency | One revenue path: either always sales+stock+GL, or document invoice-only and block double counting | `restaurant_service.py` |

**Exit criteria:** API sale creates balancing journal; stock set is absolute; settlement only succeeds with correct SKU stock move; AR totals exclude drafts; no silent stock/sale split on crash.

---

## Phase B — P1 (cross-module sync)

| ID | Issue | Proposed fix (outline) |
|----|-------|------------------------|
| B1 | CRM → sale/invoice | Add explicit “Convert to invoice/sale” APIs + service methods; store CRM refs |
| B2 | Expense → GL | `post_expense_journal` on add (or nightly posting job) |
| B3 | Accounts P&L vs ops data | `get_accounts_service` binds `FinanceService` when GL empty / always for ops P&L |
| B4 | Payroll → finance | Create expense and/or journal from payroll run |
| B5 | Predictor vs payroll | Document formula **or** drive predictor from latest payroll + MTD expenses |
| B6 | Invoice line product org check | Validate `ProductRow.organization_id` on add_line |
| B7 | Invoice confirm → stock | Decrement linked products on confirm (policy flag if service invoices) |
| B8 | Invoice PDF branding | Load org branding/logo in `export_pdf` API path |
| B9 | Documents silo | Bridge Accounts `DocumentRow` into Documents UI or bidirectional links |
| B10 | Journal error visibility | Don’t swallow all GL failures without audit/log surfacing |

**Exit criteria:** Documented sync contracts per module pair; CRM conversion optional but available; expenses/payroll visible in ledger or explicitly “ops-only” with UI labels.

---

## Phase C — P2 (refresh & access)

| ID | Issue | Proposed fix (outline) |
|----|-------|------------------------|
| C1 | Narrow React Query invalidation | Shared `invalidateAfterSale/Invoice/Expense/Inventory/Hr` helpers |
| C2 | Role change stale modules | Re-`loadMe` after user role update; optional short TTL |
| C3 | Reports module gate | Allow accountant read of finance reports **or** document manager-only |
| C4 | Restaurant API sub-perms | Enforce kitchen/cashier/settlement on backend |
| C5 | Settings → restaurant queries | Invalidate `["restaurant"]` on branding save |
| C6 | Currency/VAT profile propagation | Centralize formatters from `/me` profile |

**Exit criteria:** After a sale, inventory KPI and dashboard update without full reload; role edits apply within one navigation.

---

## Phase D — P3 (cosmetic / docs)

| ID | Issue |
|----|-------|
| D1 | Branding accent vs MUI theme |
| D2 | CRM export labeling vs manager reports |
| D3 | Document SQLite vs RLS in ops docs |
| D4 | Backup CRM/restaurant JSON files explicitly |

---

## Suggested implementation order

1. **A2** stock absolute (fast, high damage)  
2. **A1** wire Accounts into Sales (unlocks ledger)  
3. **A3** + **A7** restaurant paths  
4. **A6** transactional sale  
5. **A5** AR draft filter (quick)  
6. **A4** invoice GL (larger)  
7. Phase B finance/CRM/docs  
8. Phase C invalidation helper  

---

## Testing plan (when fixing)

| Area | Tests |
|------|-------|
| Sale + GL | API sale → journal lines balance; stock −qty |
| Stock set | PATCH to N → DB stock == N |
| Settlement | Linked SKU decrements; unlinked fails closed |
| Invoice | Confirm creates AR; paid clears; Draft excluded from AR |
| Isolation | Invoice line with other-org product_id → 400 |
| Refresh | Mutation → related query keys stale→fresh in UI tests |

---

## Out of scope for this plan

- UI redesign / Flet visual parity  
- New ERP modules  
- Real-time websocket platform (unless product mandates)

---

## Sign-off

| Role | Decision |
|------|----------|
| Engineering | Plan accepted / revised |
| Finance owner | Confirm invoice+expense GL rules |
| Ops | Accept CRM conversion scope |

**Audit recommendation:** Treat Phase A as **release blockers** for any production use of Sales, Inventory stock edits, Restaurant settlement, or Accounts AR.
