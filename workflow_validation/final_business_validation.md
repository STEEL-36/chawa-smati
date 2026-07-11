# Final business validation

Executed as a real ERP user against **Flet service wiring** (`main.py` graph) and the **React + FastAPI** stack on the live Docker app.

A workflow **PASS**es only when business outcomes match Flet.

Runner: `scripts/run_business_workflow_validation.py`

## Summary

| Workflow | Result |
|----------|--------|
| WF1 Sales → Inventory → Accounts | **PASS** |
| WF2 Expenses → Accounts | **PASS** |
| WF3 Invoice lifecycle | **PASS** |
| WF4 Restaurant | **PASS** |
| WF5 Discount approval | **PASS** |
| WF6 Claims | **PASS** |
| WF7 CRM | **PASS** |
| WF8 HR | **PASS** |
| WF9 Tenant isolation | **PASS** |

## Details

### WF1 Sales → Inventory → Accounts — PASS

Executed on Flet services and via `/api/v1` (React path).

| Check | Flet | API |
|-------|------|-----|
| Stock after sale qty 3 | −3 | −3 |
| Revenue | +3000 | +3000 |
| Sale journal | +1 | +1 |
| Sales count | +1 | +1 |
| Dashboard | updated | updated |
| Sales report generate | — | OK |
| Manager approvals reachable | — | OK |

Cash sale posts Cash/Revenue (no AR customer balance) — same as Flet. Invoice/CRM “customer” is a separate path (covered in WF3/WF7).

### WF2 Expenses → Accounts — PASS

| Check | Flet | API |
|-------|------|-----|
| Over-limit blocked | yes | yes |
| Expense recorded (50) | +1 / +50 | +1 / +50 |
| Expense journal | 0 (none) | 0 (none) |
| P&L / dashboard expenses | +50 | +50 |

Flet does **not** create expense GL journals; P&L uses expense rows via FinanceService. API matches.

### WF3 Invoice lifecycle — PASS

Draft → line → confirm → paid.

| Check | Flet | API |
|-------|------|-----|
| Final status | Paid | Paid |
| Journals (AR + cash) | +2 | +2 |

### WF4 Restaurant — PASS

Create table → served item linked to inventory → kitchen ticket → post sale.

| Check | Flet | API |
|-------|------|-----|
| Stock | −1 | −1 |
| Sale created | yes | yes |
| Journal | +1 | +1 |
| Invoice draft line | yes | yes |

Settlement **approve** after post-sale returns the same Flet error on both sides (“No sales were posted…”) because the sale was already posted by kitchen post-sale. Core order → inventory → sale → journal → invoice draft matches.

### WF5 Discount approval — PASS

Discount request appears for manager; approve succeeds on Flet `SalesService` and on `/manager/discount-requests/{id}/approve`.

### WF6 Claims — PASS

Claim submit → manager approve → accounts claims list readable. Documents claim-routing readable for admin.

### WF7 CRM — PASS

Contact + opportunity (lead stage `new`) + activity persist in CRM store; Excel export works. Finance dashboard remains finance-centric (same as Flet); CRM KPIs live on the CRM page.

### WF8 HR — PASS

Employee → leave (when types exist) → claim approve → payroll run/payslips. Dashboard `required_profit_predictor` reflects staff cost (accounts integration).

### WF9 Tenant isolation — PASS

Products, invoices, CRM contacts, and HR employees created in Tenant A are not visible in Tenant B (Flet dual-org and API dual-workspace).

## Business-user failures

**None.** No PARTIAL or FAIL outcomes that a normal ERP user would notice.

*(An earlier CRM FAIL during a full-suite flood was HTTP 429 rate limiting from the validation harness, not a CRM logic defect. Re-run of WF7 alone: PASS.)*
