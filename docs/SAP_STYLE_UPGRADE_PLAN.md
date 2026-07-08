# SAP-style full-system upgrade plan (Zenith)

**Status:** Planning — scope locked  
**Last iteration:** Full program (all waves); user confirmed **“all of them”** (includes prior **“a,b,c”** interpreted as non-exclusive, full-domain coverage).

## Locked scope

Implement **all** of the following waves in order (shared foundation before modules). Do **not** trim to a Phase‑1 subset unless explicitly revised.

| Wave | Focus |
|------|--------|
| 1 | Cross-cutting governance: audit log, posting periods, policy engine, role-scope enforcement |
| 2 | Finance: record-to-report controls, period close |
| 3 | Procurement: procure-to-pay flow, matching, approvals |
| 4 | CRM/Sales: weighted forecasting, quote flow, standardized timeline |
| 5 | Inventory: warehouse/bin, movements, valuation-safe auditing |
| 6 | HR/Payroll: time approval ladders, compliance reporting |
| 7 | Reporting/BI: unify presets/templates/scheduling, enterprise metadata and governance |

## Execution rule

Ship **wave 1 first**, then proceed sequentially so policies, audit, and periods constrain downstream modules consistently.

## Implementation trigger

No implementation should start from this document until the user explicitly requests execution (e.g. “implement the plan”, “start coding wave 1”).
