# Behavior Parity — Implementation Status

**Date:** 2026-07-10  
**Rule:** Flet is source of truth. No UI redesign.

## P0 implemented

| ID | Status | Notes |
|----|--------|-------|
| DIFF-INVCE-01 | Done | Invoice line uses catalog price when unit_price omitted |
| DIFF-INV-01 | Done | Product update uses keyword stock/min_stock |
| DIFF-EXP-01 | Done | Expense limits via created_by + user_role |
| DIFF-SALES-01 | Done | create_sale gets UserManagementService |
| DIFF-INVCE-02 | Done | Default VAT from workspace (16) |
| DIFF-REST-01 | Done | approve_settlement: sales + invoice confirm/paid + clear tickets (Flet skip unlinked) |
| DIFF-REST-02 | Done | post-sale + complete-and-post-sale API + Restaurant UI |
| DIFF-CRM-01 | Done | Stages `new` (maps legacy `lead`) |
| DIFF-ACC-01 | Done | Accounts Reports P&L + BS panels |
| DIFF-ACC-02 | Done | Interactive predictor fields on Accounts Reports |
| DIFF-HR-01 | Done | Claim approve gated to admin/manager/accountant |
| DIFF-DASH-01 | Done | Top KPIs match Flet semantics + finance snapshot |
| DIFF-RPT-01 | Done | Business engine: module/range/dept, Word/PPT/Excel/CSV/JSON, presets, pending badges |

## P1 implemented

| ID | Status |
|----|--------|
| DIFF-SALES-02 | Done — cashier desk role gate |
| DIFF-SALES-03 | Done — profit column + sale error alert |
| DIFF-INV-02 | Done — transfer product picker page 200 |
| DIFF-INVCE-03/04 | Done — email/address/notes + line price/description |
| DIFF-INVCE-05 | Done — auto PDF best-effort on confirm/paid |
| DIFF-ACC-03 | Done — server resolve_dept_scope + UI auto-lock to own dept |
| DIFF-HR-02/03 | Done — categories + receipt; recruitment `new` |
| DIFF-DOC-01 | Done — Send-To from claim routing |
| DIFF-REST-03 | Done as Flet skip (not auto-create) |
| DIFF-REST-04 | Done — waiter no floor |
| DIFF-CRM-02 | Done — contact_id, due/done, KPIs, Word/Excel/PPT exports, presets, view variants |
| DIFF-DASH-02 | Done — Top products via `/dashboard/top-products` + pulse/quick links |
| DIFF-NAV-02 | Done — while loading, `canAccess("dashboard")` only |
| DIFF-RPT-02 | Done — Manager embeds full Business Reports panel |

## Remaining (non-blocking / P3 only)

See `flet_parity/final_gap_report.md` — no open P0/P1/P2. Residuals are chrome, intentional extras, and documented nav preference.