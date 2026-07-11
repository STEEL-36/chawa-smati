# Auth Report

**Audit type:** Verification only  
**Date:** 2026-07-10  

**Question 10 — Which authentication functions are missing?**

---

## Capability matrix

| Function | API | React | Verdict |
|----------|:---:|:-----:|---------|
| Register | `POST /auth/register` | RegisterPage | **Present** |
| Login | `POST /auth/login` | LoginPage | **Present** |
| Login MFA code | `mfa_code` on login | Field reveals on MFA error | **Present** |
| Refresh tokens | `POST /auth/refresh` | Axios interceptor | **Present** |
| Logout | `POST /auth/logout` | Layout / store | **Present** |
| Session hydration | `GET /auth/me` | ProtectedRoute `loadMe` | **Present** |
| Create workspace (onboarding) | `POST /auth/workspace` | OnboardingPage | **Present** |
| Switch organization | `POST /auth/switch-organization` | AppLayout | **Present** |
| MFA status | `GET /auth/mfa/status` | Settings | **Present** |
| MFA enroll | `POST /auth/mfa/enroll` | Settings (raw api) | **Present** |
| MFA verify | `POST /auth/mfa/verify` | Settings | **Present** |
| MFA disable | `POST /auth/mfa/disable` | Settings | **Present** |
| Forgot password | `POST /auth/forgot-password` | ForgotPasswordPage | **Present** |
| Reset password | `POST /auth/reset-password` | ResetPasswordPage | **Present** |
| Dedicated change-password API | — | Settings uses login(old)+admin reset-self | **Workaround (works)** |
| Typed MFA helpers in `auth.ts` | — | Uses Settings raw calls | **Cosmetic gap** |

---

## Missing authentication functions

**None of the required mission auth capabilities are missing** (JWT access, refresh, MFA compatibility, session hydration, password reset).

### Soft gaps (not blockers)

1. No first-class `POST /auth/change-password` — self-change is composed from login + user reset.  
2. MFA enroll/verify not wrapped in `services/auth.ts` (still wired in UI).  
3. Password-reset **email delivery** depends on environment SMTP — API returns success to avoid enumeration; live email not verified in this audit.

---

## Security-related auth notes

- Login rate limiting verified in `verify_security.py`.  
- Registration gate in production verified.  
- bcrypt-only password storage verified.

---

## Verdict

**Auth parity: ~95%** — all required functions present; only polish/SMTP delivery remain.
