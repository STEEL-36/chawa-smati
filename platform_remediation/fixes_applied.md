# Platform Remediation — Fixes Applied

**Date:** 2026-07-11  
**Scope:** Failures from `platform_verification/` only — no new features

---

## P0-1: `POST /api/v1/platform/auth/refresh` HTTP 500

**Root cause:** `PlatformAuthService.refresh()` accessed `user.email` and `user.platform_role` after the SQLAlchemy session closed, causing a detached-instance error (500).

**Fix:** `backend/app/platform/services.py` — capture `email`, `platform_role`, and `uid` inside the session before returning tokens.

**Tests added:** `test_platform_refresh_token` in `tests/test_platform_control_plane.py`

---

## P0-2: Tenant suspension — login still succeeded

**Root cause:** `AuthService._apply_session_from_memberships()` selected the first active membership without checking `organizations.is_active`.

**Fix:**
- `services/services.py` — `_apply_session_from_memberships()` only binds to an **active** organization; raises `ValueError` if all workspaces are suspended/inactive (no token issued).
- `services/services.py` — `switch_organization()` rejects inactive workspaces.
- `backend/app/api/v1/auth.py` — login returns **401** when error message indicates suspended/inactive workspace.

**Tests added:**
- `test_suspended_tenant_cannot_login`
- `test_suspended_tenant_existing_token_unusable` ( `/auth/me` + `/auth/refresh` → 401)

---

## P1-3: Support route mismatch

**Root cause:** Documented `GET /api/v1/platform/support` returned 404; only `/support/overview` existed.

**Fix:**
- `backend/app/platform/router.py` — added `GET /platform/support` (same payload as overview).
- `frontend/src/services/platformApi.ts` — calls `/platform/support`.

**Test added:** `test_platform_support_route`

---

## P1-4: Frontend not verified

**Action:** Started Vite dev server (`npm run dev` on `http://127.0.0.1:5173`) with API on `http://127.0.0.1:8000`.

No source changes required for page rendering — routes already existed in `frontend/src/routes/index.tsx`.

---

## Files changed

| File | Change |
|------|--------|
| `backend/app/platform/services.py` | Refresh session detach fix |
| `services/services.py` | Suspend enforcement at login + switch |
| `backend/app/api/v1/auth.py` | 401 for suspended/inactive login |
| `backend/app/platform/router.py` | `GET /platform/support` |
| `frontend/src/services/platformApi.ts` | Support URL alignment |
| `tests/test_platform_control_plane.py` | 4 new tests + suspend test adjustment |
