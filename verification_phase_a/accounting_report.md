# Accounting Report — Phase A Verification

**Date:** 2026-07-10  
**Mode:** Audit only  
**Evidence:** `deps.py`, `AccountsService.post_*`, `InvoiceService`, `accounts.ts`, Phase A tests

---

## Workflow 2 — Sales → Journals / Reports

| Step | Expected | Observed | Result |
|------|----------|----------|--------|
| Accounts injected into Sales API | Journals on sale | `get_sales_service` passes `accounts=AccountsService(auth)` | **PASS** |
| Create sale | Inventory down + sale row | API + service tests | **PASS** |
| Journal `SALE-{id}` | Cash/Sales/COGS/Inventory | `post_sale_journal`; test finds JE | **PASS** |
| Reports update after sale | Dashboard/reports refresh | Only `["sales"]` invalidated; reports on generate | **FAIL** |

**Workflow 2: PARTIAL** (accounting OK; live report refresh not wired)

Journal pattern on cash sale (codes): Debit 1000 Cash / Credit 4000 Sales; Debit 5000 COGS / Credit 1200 Inventory.

---

## Workflow 4 — Invoices → AR / Cash journals

| Step | Expected | Observed | Result |
|------|----------|----------|--------|
| Draft invoice | Status Draft; no AR JE yet | Create + add line | **PASS** |
| Confirm | Status Confirmed + `INV-AR-{id}` | Dr 1100, Cr 4000 (+ Cr 2100 VAT) | **PASS** |
| Mark paid | Status Paid + `INV-CASH-{id}` | Dr 1000, Cr 1100 | **PASS** |
| Status/accounting sync | Status matches posting stage | confirm then paid order + tests | **PASS** |

**Workflow 4: PASS**

Caveat: if CoA missing codes, journal helpers return `False` without rolling back status (same silent pattern as sales GL).

---

## Workflow 5 — Accounts Receivable presentation

| Step | Expected | Observed | Result |
|------|----------|----------|--------|
| Draft excluded | Not in receivables | `status === "confirmed"` only | **PASS** |
| Confirmed included | In receivables | Filter + unit test | **PASS** |
| Paid excluded | Not in receivables | Paid ≠ confirmed | **PASS** |

**Workflow 5: PASS**

Implementation is **client-side** in `fetchOweOwedSummary` (`frontend/src/services/accounts.ts`). Not a server AR subledger API.

---

## Pass/fail summary (this file)

| Workflow | Verdict |
|----------|---------|
| 2 Sales accounting | **PARTIAL** (journal PASS; reports FAIL) |
| 4 Invoices | **PASS** |
| 5 AR | **PASS** |
