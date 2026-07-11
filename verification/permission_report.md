# Permission Report

**Audit type:** Verification only  
**Date:** 2026-07-10  

**Question 8 — Which permissions are missing?**

---

## Source of truth

`ROLE_ACCESS` in `models/models.py` (identical in Flet and React trees):

| Role | Modules |
|------|---------|
| admin | all 14 including settings + restaurant |
| manager | all except settings |
| accountant | dashboard, expenses, invoices, accounts, documents, claims |
| sales | dashboard, sales, crm, invoices, documents, claims, restaurant |
| inventory | dashboard, inventory, documents, claims, restaurant |
| hr | dashboard, hr, documents, claims |
| restaurant_* | dashboard, restaurant, documents, claims (+ sales for cashier) |

---

## What is implemented

| Control | Status |
|---------|--------|
| Sidebar filter via `canAccess(module)` | Present (`AppLayout.tsx`) |
| Restaurant nav gated by business type | Present |
| Restaurant action perms (`restaurantCan`) | Present on `RestaurantPage` |
| Settings Business/Branding admin-only tabs | Present |
| Users tab role-gating (admin / manager / other) | Present |
| Backend `require_module()` on routers | Present (primary enforcement) |
| Documents Inbox / Upload Template role gates | Present in UI |

---

## Missing or weak permissions

| Gap | Severity | Detail |
|-----|----------|--------|
| **`canAccess` fail-open** | **High** | If `allowedModules` is empty, `canAccess` returns `true` (`authStore.ts`) — shows all nav items |
| **No route-level module guard** | **High** | `ProtectedRoute` only checks login; deep-link `/app/accounts` still mounts UI for unauthorized roles (API 403 is backstop) |
| **Reports API scoped to dashboard** | Medium | Any role with dashboard can hit `/reports/*` if they know the URL; Flet manager reports UX is manager-scoped |
| **Sales discount approve on sales router** | Low | Unused by React; Users/Manager paths used — OK if sales role never calls it |
| **Documents template upload API** | Medium | Confirm server enforces hr/admin (UI does; verify API independently before prod) |

---

## Not missing (parity OK)

- ROLE_ACCESS matrix itself  
- Restaurant role action matrix in UI  
- Admin-only Settings branding/business  
- Manager-only discount tab on Staff Accounts  

---

## Required permission fixes before production

1. Change `canAccess` to **fail-closed** when modules empty.  
2. Add per-route module checks (or redirect) in React router.  
3. Align `/reports` `require_module` with manager (or keep dashboard but hide UI for non-managers — currently UI is orphaned anyway).
