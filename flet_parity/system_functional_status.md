# Full-system functional parity — status

**Date:** 2026-07-10  
**Tree:** `E:\deskreen-master\zenith_v5`  
**App:** http://localhost:8088/

## Fixed this pass (whole system)

| Area | Fix |
|------|-----|
| Claims self-service | Uses `get_hr_lookup` + `require_module("claims")` — no longer needs `hr` |
| Documents templates | Readable with `documents` module; upload/delete still HR/admin |
| Accounts dept reports | Uses `get_hr_lookup` — accountant no longer needs `hr` |
| Accounts claims tab | `/accounts/claims` approve/reject — works for accountant |
| Accounts staff picker | `/accounts/staff-directory` for expense limits |
| Restaurant close table | Matches Flet: invoice only (no forced inventory sales) |
| Restaurant settle/approve/close | Errors and success messages shown |
| Accounts JE/bills/bank/etc. | Mutation errors surfaced |
| Invoices create | Errors + VAT from workspace `vat_percent` in auth profile |
| Inventory stock/transfers | Errors surfaced |
| Sales discount request | Errors surfaced |
| CRM mutations | Errors surfaced |
| HR (prior pass) | half-day, names, leave defaults, claim columns, errors |

## How to verify

1. Log in as **sales** → Claims submit works  
2. Log in as **accountant** → Accounts claims + dept reports + limits user list  
3. Log in as **inventory** → Documents templates list loads  
4. Restaurant → Close table invoices without inventory link; Approve settlement still requires links  
5. Sales below list price → “Discount request submitted” (not fake sale)  
6. Expense over limit → error message  

## Residual (non-blocking)

- UI chrome differs (MUI vs Flet) — allowed  
- Fractional restaurant qty still coerced by `int()` in `create_sale` (same as Flet service)  
