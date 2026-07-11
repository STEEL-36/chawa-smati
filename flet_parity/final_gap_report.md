# Flet Parity — Final Gap Report

**Date:** 2026-07-10  
**Source of truth:** Flet (`ui/`)  
**Working tree:** `E:\deskreen-master\zenith_v5`  
**Rule:** List **only remaining** differences. Stack may differ; business behavior must not.

---

## Verdict

**No P0, P1, or P2 business-behavior gaps remain** for the previously open thin areas (Settings business report builder, CRM store/workflows, Accounts dept scope, Manager report embed).

Residual items below are **P3 / intentional / cosmetic** only. A business user should obtain the same business results and workflow outcomes as Flet.

---

## Closed this pass (was P0–P2)

| ID | Was | Now | What matched Flet |
|----|-----|-----|-------------------|
| DIFF-RPT-01 / RPT-P0-* | P0 Partial | **Done** | `services/business_reports.py` + `/reports/business/preview|export|presets` — modules, range, dept lock, inventory refs, audits/transfers, Word/Excel/PPT/CSV/JSON, persist metadata |
| DIFF-RPT-02 / RPT-P1-1 | P1 | **Done** | Manager embeds `<ReportsPage embedded />` (same engine as Flet `report_only=True`) |
| RPT-P1-2..4 / smoke+print | P1–P2 | **Done** | Presets, pending badges, pagination, smoke test, print HTML |
| DIFF-CRM-02 / CRM-P0-* | P0–P1 Partial | **Done** | `contact_id`, `expected_close`, activity `summary`/`due_date`/`status`/`owner`, mark done, Flet KPIs, exports, presets, `_next_id` |
| CRM-P1-2 / view variants | P1 | **Done** | `/crm/view-variants` + Activities UI save/apply/delete |
| CRM-P2-2 deep-links | P2 | **Done** | `SectionTabs syncUrl` + Manager links `?tab=pipeline\|overview` |
| DIFF-ACC-03 | P1 Partial | **Done** | Server `resolve_dept_scope` + filter by `employee.user_id`; UI auto-locks non-admin to own dept / unassigned |

---

## Remaining differences (P3 / non-blocking only)

| ID | Sev | Area | Difference | Why not P0–P2 |
|----|-----|------|------------|----------------|
| GAP-UI-01 | P3 | Chrome | React uses MUI controls vs Flet controls; layouts are not pixel-identical | Explicitly allowed: technology stack may differ; no redesign required |
| GAP-NAV-01 | P3 | Nav | Restaurant nav fail-closed in React vs Flet exception (documented earlier as prefer React) | Security-positive; not a business-result mismatch |
| GAP-CLM-01 | P3 | Claims | Self-service claim UX dialog vs Flet inline presentation | Same submit/approve outcomes |
| GAP-USR-01 | — | Users | React discount-% editor exists; Flet Staff Accounts does not | Intentional React capability supporting Sales discount allowance |
| GAP-DASH-03 | P3 | Dashboard | Required-profit predictor also reachable from Dashboard in React; Flet keeps it on Accounts | Accounts interactive predictor matches Flet; Dashboard placement is extra, not wrong math |
| GAP-RPT-LEGACY | P3 | Reports route | Standalone `/app/reports` still available in addition to Manager embed | Same business engine; Flet only embeds in Manager — extra entry is harmless |
| GAP-CRM-CSV | P3 | CRM export | React CSV/JSON export work; Flet UI listed them but fell through to xlsx | Fixed Flet bug on purpose so formats match labels |

---

## Success criteria checklist

| Criterion | Status |
|-----------|--------|
| Same inputs / outputs for CRM contacts, opps, activities | Met |
| Same CRM KPIs (contacts, pipeline open $, won $, activities due) | Met |
| Same business report modules, range, dept scope, grid headers | Met |
| Same export formats (Word / Excel / PPT / CSV / JSON) | Met |
| Same Manager business-report workflow (embedded engine) | Met |
| Same Accounts dept report non-admin lock | Met |
| Same accounting / inventory / sales / restaurant rules from prior parity passes | Met (unchanged this pass) |

---

## Files touched (this pass)

- `services/business_reports.py`, `backend/app/api/v1/reports.py`
- `services/department_reports.py`, `backend/app/api/v1/accounts.py`
- `backend/app/api/v1/crm.py`, `utils/report_exports.py`
- `frontend/src/pages/ReportsPage.tsx`, `ManagerPage.tsx`, `CrmPage.tsx`, `AccountsPage.tsx`
- `frontend/src/services/reports.ts`, `crm.ts`

---

*End of remaining-gap list. No open P0 / P1 / P2 items.*
