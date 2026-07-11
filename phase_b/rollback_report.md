# Phase B — Rollback Report

**Date:** 2026-07-10  
**Scope:** Forced failure tests for stock, journal, invoice accounting; compensating rollback to prevent orphaned sales

---

## Verdict: **PASS**

Automated tests prove stock failures leave no sale; journal failures compensate sale + stock; invoice AR/cash journal failures revert invoice status.

---

## Hardening (accounting reliability)

| Path | Before | After |
|------|--------|-------|
| `SalesService.create_sale` | GL errors swallowed; sale could orphan without journal | `_require_sale_journal` — on GL failure delete sale, restore stock, raise |
| `SalesService.approve_discount_request` | Same swallow | Same fail-closed + discount request reverted to `pending` |
| `InvoiceService.confirm` | Confirm committed then silent GL fail | Confirm reverts to **Draft** if AR JE fails |
| `InvoiceService.mark_paid` | Paid committed then silent GL fail | Paid reverts to **Confirmed** if cash JE fails |

Wired when `AccountsService` is injected (API deps always inject it for sales/invoices/restaurant).

---

## Scenario matrix

| ID | Scenario | Result |
|----|----------|--------|
| RB-1 | Force insufficient stock during sale → no `SaleRow`, stock unchanged | **PASS** (`test_sale_stock_failure_no_sale_row_and_stock_unchanged`) |
| RB-2 | Force `post_sale_journal` → `False` → sale deleted, stock restored, no `SALE-*` JE | **PASS** (`test_sale_journal_failure_compensates_sale_and_stock`) |
| RB-3 | Successful sale → stock down + `SaleRow` + `SALE-{id}` journal | **PASS** (`test_sale_success_creates_journal_no_orphan`) |
| RB-4 | Force confirm JE failure → invoice remains Draft, no `INV-AR-*` | **PASS** (`test_invoice_confirm_journal_failure_reverts_to_draft`) |
| RB-5 | Force paid JE failure → invoice remains Confirmed, no `INV-CASH-*` | **PASS** (`test_invoice_paid_journal_failure_reverts_to_confirmed`) |

Test file: `tests/test_phase_b_reliability.py`

---

## Design note

Stock+sale still commit in one DB session; GL posts in a follow-up session. Fail-closed **compensating transaction** restores invariants if GL fails (same reliability goal as a single distributed transaction without requiring a multi-session XA rewrite).
