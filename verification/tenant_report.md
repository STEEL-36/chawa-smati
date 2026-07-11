# Tenant Report

**Audit type:** Verification only  
**Date:** 2026-07-10  

**Question 9 — Which tenant functions are missing?**

---

## Capability matrix

| Capability | Flet | FastAPI | React UI | Verdict |
|------------|:----:|:-------:|:--------:|---------|
| Create first workspace | Yes | `POST /auth/workspace` | Onboarding | **Present** |
| List memberships | Yes | `/auth/me` (+ unused `/organizations/mine`) | Auth store | **Present** |
| Switch organization | Yes | `POST /auth/switch-organization` | AppLayout Select (when >1 org) | **Present** |
| Org-scoped data (`organization_id`) | Yes | JWT org + services | Relies on token | **Present** |
| PostgreSQL RLS wiring | Prod path | Verified in security suite | N/A | **Present** |
| Staff members (create/role/active) | Yes | `/users` | Users + Settings | **Present** |
| Create **additional** workspace after first | Possible via auth flows | API supports workspace create | **No dedicated multi-org create UI** | **Partial / missing UX** |
| Invite member by email link | Not primary Flet path | No invite API | No | **N/A / missing both** |
| Cross-tenant isolation tests | Scripts | `verify_security` + pytest | N/A | **Present** |

---

## Missing tenant functions (vs product expectations)

1. **Post-onboarding “Add another workspace” UI** — API can create; React only uses create during onboarding.  
2. **Dedicated org admin console** beyond Settings profile — not in Flet either as a separate module.  
3. **`GET /organizations/mine` unused** — not a functional gap if `/me` is complete.

---

## Isolation risks (not missing features, but related)

- Org switch refreshes tokens; UI must remount queries (TanStack keys generally include session — verify after switch in live QA).  
- Fail-open `canAccess` can show wrong modules until `/me` loads — tenant UX issue as well as permission issue.

---

## Verdict

Core multi-tenancy (create first org, switch, isolate, members) is **present**.  
Missing: polished **multi-workspace create** after first login.
