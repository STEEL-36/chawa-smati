# Phase A Results

**Date:** 2026-07-10  
**Outcome:** All Phase A **P0** items implemented and covered by automated tests.  
**P1/P2:** Not started (per instructions).

---

## Files changed

| File | Change |
|------|--------|
| `backend/app/deps.py` | Inject `AccountsService` into sales, finance, invoices, restaurant factories |
| `services/services.py` | `set_stock`; atomic `create_sale`; invoice accounts hooks; `post_invoice_confirm_journal` / `post_invoice_paid_journal` |
| `services/restaurant_service.py` | Inventory SKU resolve; fail-closed settlement; close_table posts sales first |
| `backend/app/api/v1/inventory.py` | Stock PATCH → `set_stock` (absolute) |
| `frontend/src/services/accounts.ts` | AR = Confirmed only (exclude Draft) |
| `tests/test_phase_a_integrity.py` | **New** Phase A integrity tests |
| `integration_audit/phase_a_completion_report.md` | **New** |
| `integration_audit/phase_a_results.md` | **New** (this file) |

No schema migrations. No UI redesign.

---

## Tests added

| Test | Covers |
|------|--------|
| `test_api_sale_posts_journal_and_decrements_stock` | A1 API GL + stock |
| `test_create_sale_atomic_stock_and_row` | A1 + A6 service path |
| `test_stock_patch_sets_absolute_increase_decrease_correction` | A2 |
| `test_settlement_requires_inventory_link_and_uses_sku` | A3 |
| `test_invoice_confirm_and_paid_post_journals` | A4 |
| `test_ar_summary_excludes_draft_invoices` | A5 |

---

## Tests passed

```
python -m pytest tests -q
→ 58 passed, coverage 69.22% (fail-under=69)
```

Including prior suite + 6 new Phase A tests.

---

## Remaining P1 issues (not fixed)

- CRM → sale/invoice conversion  
- Expense → GL journals  
- Bind FinanceService into Accounts P&L on API  
- Payroll → expense/GL  
- Predictor vs payroll-run alignment  
- Invoice line `product_id` org validation  
- Invoice confirm → inventory decrement (product lines)  
- Invoice PDF branding load  
- Documents silo (staff vs accounts docs)  
- Surface GL posting failures (not silent skip)

---

## Remaining P2 issues (not fixed)

- Broad React Query invalidation after sale/invoice/expense/inventory/HR  
- Role-change session refresh  
- Reports module access for accountant  
- Restaurant sub-permissions on API  
- Settings branding → invalidate restaurant queries  
- Currency/VAT centralization from profile  

---

## Verification checklist (manual)

1. Record a sale → Accounts journals show `SALE-{id}`  
2. Set stock to current value → quantity unchanged (not doubled)  
3. Approve restaurant settlement without inventory link → error toast/message  
4. Confirm invoice → `INV-AR-{id}` journal; mark paid → `INV-CASH-{id}`  
5. Accounts Owe & Owed → Draft invoices excluded from receivables  

---

## Next

Start **Phase B (P1)** only when product owner prioritizes cross-module sync beyond P0 ledger/stock integrity.
