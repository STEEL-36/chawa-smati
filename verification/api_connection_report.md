# API Connection Report

**Audit type:** Verification only  
**Date:** 2026-07-10  

**Questions 5–7 — API endpoints not connected; CRUD missing; reports missing**

Base path: `/api/v1`

---

## 1. Router coverage (all present)

| Router | Connected to React? |
|--------|---------------------|
| auth | Yes |
| organizations | Partial (`/mine` unused; orgs via `/auth/me`) |
| dashboard | Yes |
| inventory | Yes |
| sales | Partial |
| expenses | Yes |
| invoices | Partial |
| accounts | Yes |
| hr | Partial |
| users | Yes |
| documents | Partial |
| claims | Yes |
| settings | Yes |
| crm | Partial |
| restaurant | Yes (no bulk PUT) |
| manager | Yes |
| reports | **API yes / UI orphan** |
| uploads | Partial (complete via legacy mount) |
| public | Yes |

---

## 2. Backend endpoints with no (or weak) frontend connection

| Endpoint | Status |
|----------|--------|
| `GET /organizations/mine` | Unused (covered by `/auth/me`) |
| `GET /sales/revenue` | Not called |
| `POST /sales/discount-requests/{id}/approve\|reject` | Unused; UI uses `/users` + `/manager` |
| `POST /invoices/{id}/cancel` | **API only — no React** |
| `DELETE /invoices/{id}` | **API only — no React** |
| `PUT /crm` | Unused |
| `PUT /restaurant` | Unused |
| `GET /settings/logo` | Unused (branding/from-session) |
| `POST /reports/persist` | Unused |
| `GET /reports/runs`, `POST /reports/generate`, export | Called only from orphaned `ReportsPage` |
| `GET /documents/claim-routing` | Unused (settings routing used) |

### Fragile connection

| Call | Risk |
|------|------|
| `POST /uploads/session/{id}/complete` | Served by **legacy** `api/upload_routes.py`, not `v1/uploads.py` |

---

## 3. CRUD gaps (React UI vs Flet)

| Module | Create | Read | Update | Delete | Notes |
|--------|:------:|:----:|:------:|:------:|-------|
| Inventory products | ✓ | ✓ | ✓ | ✓ | OK |
| Inventory transfers | ✓ | ✓ | approve/reject | cancel | OK |
| Sales | ✓ | ✓ | — | — | Neither side updates sales |
| Expenses | ✓ | ✓ | — | ✓ | OK |
| Invoices | ✓ | ✓ | draft settings | **✗ UI** | Cancel/delete API unused |
| Invoice lines | ✓ | ✓ | — | **✗** | No remove_line API/UI |
| Accounts CoA / journals / bills | ✓ | ✓ | limited | limited | Near parity |
| HR employees | ✓ | ✓ | **✗** | terminate only | No update_employee API |
| CRM contacts/opps/activities | ✓ | ✓ | ✗ | ✗ | Append-only both sides |
| Documents staff | ✓ | ✓ | ack | ✓ | No archive/download |
| Letter templates | ✓ | ✓ | — | **✗** | No delete/download |
| Claims | ✓ | ✓ | — | — | Approve elsewhere |
| Users | ✓ | ✓ | role/active/pwd | — | OK |
| Restaurant entities | ✓ | ✓ | ✓ | ✓ | Role-gated |
| Settings profile/branding | ✓ | ✓ | ✓ | — | OK |

---

## 4. Reports missing or incomplete

| Report | Flet | React/API |
|--------|------|-----------|
| Accounts P&L | Yes | **Connected** |
| Accounts Balance Sheet | Yes | **Connected** |
| Accounts department reports | Yes | **Connected** |
| Manager business reports (filters/presets/multi-format) | Yes | API exists; **UI not routed** |
| CRM export (CSV/Word/Excel) | Yes | **Missing** |
| Restaurant shift CSV | Yes | **Connected** (client export) |
| Invoice PDF | Yes | **Connected** |
| Finance profit predictor | Flet accounts | **Missing API** |

---

## Score notes

API surface is broad and mostly wired. Gaps are concentrated in invoice lifecycle UI, reports routing, CRM export, and a few unused endpoints — not missing routers for whole modules.
