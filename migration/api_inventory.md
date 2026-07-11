# API Inventory

**Source of truth for business rules:** `services/services.py` (Flet reference).  
**HTTP surface (target):** FastAPI routers wrapping those services.

---

## 1. Legacy (Flet) HTTP surface

| Method | Path | Purpose |
|--------|------|---------|
| * | `/` | Flet UI (WebSocket) |
| GET | `/api/v1/uploads/session/{id}` | Upload session status |
| POST | `/api/v1/uploads/session/{id}/complete` | Complete upload |
| PUT | `/api/v1/uploads/direct/{token}` | Direct body upload |
| GET | `/api/v1/uploads/file/{key}` | Signed download |
| GET | `/api/v1/uploads/bridge/{token}` | Browser upload bridge |

All other business operations were **in-process** (no REST).

---

## 2. Target FastAPI routers (`backend/app/api/v1/`)

| Router | Module | Typical resources |
|--------|--------|-------------------|
| `auth.py` | Auth | register, login, refresh, logout, me, MFA, password reset, org switch |
| `organizations.py` | Tenancy | list/create/switch workspaces |
| `dashboard.py` | dashboard | summary, activity, series, low stock |
| `inventory.py` | inventory | products CRUD, transfers |
| `sales.py` | sales | sales, discount requests |
| `expenses.py` | expenses | expenses CRUD |
| `invoices.py` | invoices | invoices, lines, PDF |
| `accounts.py` | accounts | CoA, journals, bills, bank, budgets, assets, P&L/BS |
| `hr.py` | hr | employees, leave, payroll, recruitment, appraisals, claims |
| `users.py` | users | members, roles, limits, discounts |
| `documents.py` | documents | my docs, inbox, acknowledge, templates upload, claim-routing read |
| `claims.py` | claims | my claims |
| `settings.py` | settings | profile, branding, logo, routing, security |
| `crm.py` | crm | contacts, pipeline, activities (JSON) |
| `restaurant.py` | restaurant | tables, tickets, menu, settle (JSON) |
| `manager.py` | manager | approval queue aggregates |
| `reports.py` | reports | generate / export |
| `uploads.py` | platform | upload sessions (parity with legacy) |
| `public.py` | public | signed restaurant menu / order |

OpenAPI: `/api/docs` (or `/api/v1/docs` depending on mount).

---

## 3. Auth contract (must match Flet behavior)

| Endpoint behavior | Notes |
|-------------------|-------|
| Login → access + refresh JWT | Hydrate `AuthService` per request |
| Refresh | Rotate/validate refresh token |
| MFA enroll/confirm/disable | TOTP parity with Flet Security tab |
| `GET /me` | user, org_id, organizations, profile, allowed_modules, role |

---

## 4. Authorization

Every protected route must call the same module gate as `@guarded_service` / `ROLE_ACCESS` (`migration/modules.md`).

---

## 5. Gap tracking

| Area | Status |
|------|--------|
| Router coverage for 14 modules | Present |
| Documents inbox + acknowledge | Added `GET /documents/inbox`, `POST /documents/staff/{id}/acknowledge` |
| Letter template upload | Added `POST /documents/templates/from-session` |
| OpenAPI published | `/api/docs` on backend |
| Upload signed URLs for logo preview | Present via uploads router |
| Public QR restaurant | Present via `public.py` |
