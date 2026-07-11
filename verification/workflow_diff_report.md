# Workflow Diff Report

**Audit type:** Verification only  
**Date:** 2026-07-10  

**Question 3 — Which workflows differ from the original?**

---

## Critical journeys

| ID | Workflow | Flet | React | Verdict |
|----|----------|------|-------|---------|
| W1 | Register → Onboarding → Dashboard | `auth_views.py` | Register → `/onboarding` → `createWorkspace` | **SAME** |
| W2 | Login + MFA | MFA field reveal; Settings enroll | Same + `/auth/mfa/*` | **SAME** |
| W3 | Org switch | Shell picker | `AppLayout` Select + `switchOrganization` | **SAME** |
| W4 | Inventory CRUD + transfer approve | `main_views` + transfers | `InventoryPage` | **SAME** |
| W5 | Record sale | Sales form | Sales dialog | **SAME** |
| W5b | Restaurant cashier settle from **Sales** | Cashier Desk + Pending Payment Tickets on Sales | Settlement on **Restaurant Ops** only | **DIFFERS (relocated)** |
| W6 | Discount request → approve | Sales request; Users/Manager approve | Same split | **SAME** |
| W7 | Invoice create → line → confirm → PDF | `invoice_view` | `InvoicesPage` | **SAME** (PDF UX differs) |
| W7b | Invoice cancel / delete | Present in Flet | API exists; **no React UI** | **DIFFERS / incomplete** |
| W8 | Expense create / delete | Present | Present | **SAME** |
| W9 | Claim submit → approve | Claims + Manager/HR | Same | **SAME** |
| W10 | Accounts journal / P&L / BS | Accounts tabs | Same | **SAME** |
| W11 | HR hire / leave / payroll | HR tabs | Same tabs; **no employee edit** | **PARTIAL** |
| W12 | Document upload → inbox acknowledge | Documents | Documents | **SAME** |
| W12b | Document download / archive / template delete | Flet | **No API/UI** | **DIFFERS / missing** |
| W13 | Restaurant table → kitchen → settle | Restaurant view | Restaurant page + public menu | **SAME** |
| W14 | Manager approvals + handover + SLA | Manager view | Manager page | **SAME** |
| W15 | Logo upload + branding | Settings | Settings | **SAME** |
| W16 | Manager / Settings business reports export | Full filter/preset suite | API exists; **`ReportsPage` not routed** | **DIFFERS / incomplete** |
| W17 | CRM report export | Export + presets | Stage summary table only | **DIFFERS / incomplete** |
| W18 | Forgot / reset password | Limited in Flet primary path | Dedicated pages + API | **React richer** (not a regression) |

---

## Workflows that differ (behavior)

1. **Restaurant payment approval path** — Flet exposes cashier desk on Sales; React keeps settlement under Restaurant Ops.  
2. **Invoice lifecycle** — cancel/delete not exposed in React UI.  
3. **Business reports** — generate/export UI orphaned (`ReportsPage.tsx` exists, not in `routes/index.tsx`).  
4. **CRM exports** — no Word/Excel/CSV export parity.  
5. **Document archive/download** — Flet-only.  
6. **HR employee update** — Flet service method; no React/API update path.

---

## Workflows that match

Register/onboard, login/MFA, org switch, inventory+transfers, standard sales, discounts, expenses, claims, accounts GL reports, restaurant floor/kitchen/shift, manager approvals, logo/branding, documents upload+ack.

---

## Score contribution

**Workflow parity estimate: 82%**  
(Core ERP journeys work; report export + invoice cancel + restaurant Sales IA + doc download hold it below 90%.)
