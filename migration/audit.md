# Phase 1 — System Audit (Flet Reference)

**Product:** Chawa Smati (BizTrack)  
**Reference root (DO NOT MODIFY):** `deskreen-master/zenith_v5/`  
**Audit date:** 2026-07-09  
**Mission:** Technology migration only (Flet → React + TypeScript + MUI + FastAPI + PostgreSQL + Docker). UI/UX/workflows/permissions must remain identical.

---

## 1. Executive summary

| Dimension | Current (reference) | Target |
|-----------|---------------------|--------|
| UI | Flet WebSocket app (`ui/`, `main.py`) | React 18 + TypeScript + Vite + MUI |
| API | In-process Python services | FastAPI REST + OpenAPI |
| Auth | In-memory `AuthService` session (+ MFA) | JWT access + refresh + MFA parity |
| DB | SQLAlchemy 2 (`database/db.py`); SQLite local / PostgreSQL prod | PostgreSQL + Alembic |
| Deploy | `python main.py` / legacy compose | Docker: frontend + backend + Postgres |

**Hard rule:** Preserve the Flet tree completely. It is the visual and behavioral source of truth.

---

## 2. Reference architecture

```
Browser ──WebSocket──► Flet (main.py)
                          │
                          ├─ ui/*_view.py          (screens)
                          ├─ services/services.py  (business logic)
                          ├─ database/db.py        (ORM + RLS hooks)
                          └─ models/models.py      (ROLE_ACCESS, dataclasses)

Thin FastAPI shell (asgi_app.py):
  /api/v1/uploads/*  +  mount "/" → Flet
```

### Entry points (reference)

| File | Role |
|------|------|
| `main.py` | Session services, nav shell, screen router, public restaurant route |
| `asgi_app.py` | FastAPI + Flet mount |
| `worker.py` | Background jobs (`invoice_pdf`, `upload_process`) |

---

## 3. Design tokens (must match React)

Source: `ui/theme.py`, `utils/app_branding.py`

| Token | Light | Dark | Notes |
|-------|-------|------|-------|
| Brand blue (primary) | `#2C3E9A` | `#7B93E8` | `APP_BRAND_BLUE` |
| Brand orange | `#F16E22` | `#FF8C4A` | Secondary CTA |
| Background | `#F8FAFC` | `#09090B` | |
| Surface / card | `#FFFFFF` | `#141416` / `#18181B` | |
| Border | `#E2E8F0` | `#2E2E33` | |
| Text | `#0F172A` | `#F4F4F5` | |
| Muted | `#64748B` | `#A1A1AA` | |
| Nav | `#FFFFFF` | `#0F0F10` | |
| Success / danger / warn / info | `#059669` / `#DC2626` / `#D97706` / `#2563EB` | lighter variants | |
| Radius | 8 / 12 / 16 | same | SM / MD / LG |

**Typography:** Flet default stack with weight hierarchy (W_600 titles, muted 11–13px captions). React must not introduce Inter-as-brand redesign; match sizes/weights/spacing of Flet screens.

**Product name:** `Chawa Smati` — logo `/assets/chawa_smati_logo.png`.

---

## 4. Navigation shell (must match)

Source: `main.py` → `ALL_NAV` + restaurant insert

| Order | Key | Label | Module gate |
|------:|-----|-------|-------------|
| 1 | `dashboard` | Dashboard | `dashboard` |
| 2 | `manager` | Manager Ops | `manager` |
| 3 | `inventory` | Inventory | `inventory` |
| 4 | `sales` | Sales | `sales` |
| 5 | `crm` | CRM | `crm` |
| 6 | `expenses` | Expenses | `expenses` |
| 7 | `invoices` | Invoices | `invoices` |
| 8 | `claims` | My Claims | `claims` |
| 9 | `accounts` | Accounts | `accounts` |
| 10 | `hr` | Human Resources | `hr` |
| 11 | `users` | Staff Accounts | `users` |
| 12 | `documents` | Documents | `documents` |
| 13* | `restaurant` | Restaurant Ops | `restaurant` + restaurant business type |
| 14 | `settings` | Admin Portal | `settings` |

Shell behaviors to preserve:

- Desktop: left sidebar + brand header + workspace switcher + theme toggle + user/logout  
- Tablet: navigation rail  
- Phone: bottom nav + drawer “More” + optional quick actions  
- Deep links: Accounts / CRM subtabs from Dashboard / Manager / Sales  

---

## 5. Auth & multi-tenancy (must match)

| Flow | Reference behavior |
|------|--------------------|
| Register | Public gate; creates user; **no org yet** → onboarding |
| Login | Email/password; MFA field when required; rate limit |
| Onboarding | Workspace name, type, currency, VAT %, timezone |
| Org switch | Membership role becomes effective RBAC role |
| Logout | Clears session → landing |
| MFA | Enroll (secret + URI), confirm TOTP, disable with password+code |

Tenant isolation:

1. `organization_id` on business rows  
2. `AuthService` + `_org_id()` in services  
3. Postgres RLS (`app.current_org_id`) in production  

Effective role = **membership role**, not global `users.role`.

---

## 6. Business logic reuse rule

Canonical logic lives in:

- `services/services.py` (Auth, Inventory, Sales, Expenses, Finance, Invoices, Accounts, HR, Users, Documents, Logo, Templates, ClaimRouting, …)
- `services/reporting.py`
- `services/job_service.py`
- `utils/*` (security, MFA, storage, uploads, PDF, org settings)

**Migration approach:** wrap these with FastAPI routers; do not rewrite working rules.

---

## 7. Data stores

| Store | Contents |
|-------|----------|
| SQLAlchemy tables (`database/db.py`) | Users, orgs, members, inventory, sales, expenses, invoices, GL, HR, docs, jobs, audits, reports, uploads (~43 tables) |
| Org `settings_json` / JSON files | CRM, restaurant ops, branding (legacy file fallback under `uploads/`) |
| Object storage | Logos, documents, invoice PDFs (`uploads/`, MinIO in Docker) |

Schema evolution today: imperative `database/migrations.py` (not Alembic in the pure Flet tree). Target stack should add Alembic without changing table semantics.

---

## 8. Existing parallel stack (status)

A FastAPI + React + Docker stack already exists at **`E:\deskreen-master\zenith_v5`** (and Docker on `:8088`). It preserves Flet paths and wraps services.

**Critical gap vs this mission:** React theme/layout currently diverge from Flet (e.g. Inter font, different background `#F4F6FB`, generic MUI drawer). See `migration/ui_fidelity_gap.md`.

Phase 1 treats Flet as the only visual source of truth. Subsequent phases must close fidelity gaps screen-by-screen.

---

## 9. Related Phase 1 docs

| Doc | Purpose |
|-----|---------|
| `migration/screens.md` | Screen-by-screen inventory |
| `migration/workflows.md` | End-to-end user journeys |
| `migration/modules.md` | Module ↔ UI ↔ service ↔ RBAC map |
| `migration/ui_fidelity_gap.md` | React vs Flet visual/behavior gaps |

---

## 10. Success criteria (from mission)

1. Looks the same as Flet (side-by-side screenshot test)  
2. Behaves the same (flows, labels, permissions)  
3. Preserves business rules and tenant isolation  
4. Production-ready via Docker  
5. Flet reference remains untouched  
