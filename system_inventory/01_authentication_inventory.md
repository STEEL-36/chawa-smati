# Authentication Technical Inventory

## 1. Login Routes & Flows
*   **Tenant Login Route:**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `POST /api/v1/auth/login`
    *   **Function:** `login(body: LoginIn)`
    *   **Service Layer Called:** `AuthService.login(email, password, mfa_code)` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **Platform Login Route:**
    *   **File:** [backend/app/platform/router.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/router.py)
    *   **Route:** `POST /api/v1/platform/auth/login`
    *   **Function:** `platform_login(body: PlatformLoginIn, request: Request)`
    *   **Service Layer Called:** `PlatformAuthService.login(email, password, mfa_code, ip_address, user_agent)` in [backend/app/platform/services.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/services.py)

---

## 2. Logout Routes & Flows
*   **Tenant Logout Route:**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `POST /api/v1/auth/logout`
    *   **Function:** `logout(auth: Annotated[AuthService, Depends(get_current_auth)])`
    *   **Service Layer Called:** `AuthService.logout()` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **Platform Logout Route:**
    *   **File:** [backend/app/platform/router.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/router.py)
    *   **Route:** `POST /api/v1/platform/auth/logout`
    *   **Function:** `platform_logout(request: Request, auth: Annotated[PlatformAuth, Depends(get_current_platform_auth)])`
    *   **Service Layer Called:** `PlatformAuthService.logout(platform_user_id, access_jti, ip_address)` in [backend/app/platform/services.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/services.py)

---

## 3. Refresh Token Routes
*   **Tenant Token Refresh Route:**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `POST /api/v1/auth/refresh`
    *   **Function:** `refresh(body: RefreshIn)`
    *   **Service Layer Called:** `hydrate_auth(user_id, org_id)` in [backend/app/auth/session.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/session.py)
*   **Platform Token Refresh Route:**
    *   **File:** [backend/app/platform/router.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/router.py)
    *   **Route:** `POST /api/v1/platform/auth/refresh`
    *   **Function:** `platform_refresh(body: PlatformRefreshIn)`
    *   **Service Layer Called:** `PlatformAuthService.refresh(refresh_token)` in [backend/app/platform/services.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/services.py)

---

## 4. Password Reset Flows
*   **Tenant Forgot Password Request:**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `POST /api/v1/auth/forgot-password`
    *   **Function:** `forgot_password(body: ForgotPasswordIn)`
    *   **Token Generation:** `create_password_reset_token(user_id, email)` in [backend/app/auth/password_reset.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/password_reset.py)
*   **Tenant Reset Password Execution:**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `POST /api/v1/auth/reset-password`
    *   **Function:** `reset_password(body: ResetPasswordIn)`
    *   **Validation:** `verify_password_reset_token(token)` in [backend/app/auth/password_reset.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/password_reset.py)
    *   **Application:** `apply_password_reset(user_id, new_password)` in [backend/app/auth/password_reset.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/password_reset.py)

---

## 5. Multi-Factor Authentication (MFA) Flows
*   **MFA Status Inquiry:**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `GET /api/v1/auth/mfa/status`
    *   **Function:** `mfa_status(auth: Annotated[AuthService, Depends(get_current_auth)])`
    *   **Service Layer Called:** `AuthService.mfa_status()` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **MFA Enrollment Initialization:**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `POST /api/v1/auth/mfa/enroll`
    *   **Function:** `mfa_enroll(auth: Annotated[AuthService, Depends(get_current_auth)])`
    *   **Service Layer Called:** `AuthService.begin_mfa_enrollment()` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   **TOTP Generation Helper:** `generate_totp_secret()` and `provisioning_uri(secret, email)` in [utils/mfa.py](file:///E:/deskreen-master/zenith_v5/utils/mfa.py)
*   **MFA Verification (Enable):**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `POST /api/v1/auth/mfa/verify`
    *   **Function:** `mfa_verify(body: MfaVerifyIn, auth: Annotated[AuthService, Depends(get_current_auth)])`
    *   **Service Layer Called:** `AuthService.complete_mfa_enrollment(code)` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   **TOTP Verification Helper:** `verify_totp(secret, code)` in [utils/mfa.py](file:///E:/deskreen-master/zenith_v5/utils/mfa.py)
*   **MFA Deactivation:**
    *   **File:** [backend/app/api/v1/auth.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/auth.py)
    *   **Route:** `POST /api/v1/auth/mfa/disable`
    *   **Function:** `mfa_disable(body: MfaDisableIn, auth: Annotated[AuthService, Depends(get_current_auth)])`
    *   **Service Layer Called:** `AuthService.disable_mfa(password, code)` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)

---

## 6. JWT Generation
*   **Tenant Access & Refresh Tokens:**
    *   **File:** [backend/app/auth/jwt.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/jwt.py)
    *   **Functions:**
        *   `create_access_token(*, sub, user_id, org_id, role)`
        *   `create_refresh_token(*, sub, user_id, org_id)`
        *   `create_impersonation_access_token(*, sub, user_id, org_id, role, platform_user_id, read_only)`
*   **Platform Operator Access & Refresh Tokens:**
    *   **File:** [backend/app/platform/jwt.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/jwt.py)
    *   **Functions:**
        *   `create_platform_access_token(*, sub, platform_user_id, platform_role, jti)`
        *   `create_platform_refresh_token(*, sub, platform_user_id, platform_role, jti)`

---

## 7. JWT Validation
*   **Tenant JWT Verification:**
    *   **File:** [backend/app/auth/jwt.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/jwt.py)
    *   **Functions:**
        *   `decode_token(token)`
        *   `verify_token(token, *, expected_type)`
    *   **Security Dependency Middleware:** `get_current_auth` and `get_optional_auth` in [backend/app/auth/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/dependencies.py)
*   **Platform Operator JWT Verification:**
    *   **File:** [backend/app/platform/jwt.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/jwt.py)
    *   **Functions:**
        *   `verify_platform_token(token, *, expected_kind)`
    *   **Security Dependency Middleware:** `get_current_platform_auth` in [backend/app/platform/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/dependencies.py)

---

## 8. Session Handling
*   **Stateless Session Hydration (Tenant):**
    *   **File:** [backend/app/auth/session.py](file:///E:/deskreen-master/zenith_v5/backend/app/auth/session.py)
    *   **Function:** `hydrate_auth(*, user_id, org_id)`
    *   **Description:** Instantiates the legacy `AuthService` state machine per HTTP request based on JWT payload user and organization IDs.
*   **Active Session Validation (Platform Operators):**
    *   **File:** [backend/app/platform/dependencies.py](file:///E:/deskreen-master/zenith_v5/backend/app/platform/dependencies.py)
    *   **Function:** `get_current_platform_auth(credentials)`
    *   **Description:** Verifies database records in `platform_sessions` to ensure token JTI has not been revoked.
*   **Idle Timeout Policies (Tenant):**
    *   **File:** [utils/session_policy.py](file:///E:/deskreen-master/zenith_v5/utils/session_policy.py)
    *   **Functions:**
        *   `touch_session(auth)`
        *   `check_session_idle(auth)`
    *   **Description:** Updates and checks the in-memory or Redis-based last activity timestamp for the session.

---

## 9. Token Storage
*   **Frontend storage:**
    *   **Files:**
        *   [frontend/src/store/authStore.ts](file:///E:/deskreen-master/zenith_v5/frontend/src/store/authStore.ts)
        *   [frontend/src/services/api.ts](file:///E:/deskreen-master/zenith_v5/frontend/src/services/api.ts)
    *   **Storage Location:** Browser `localStorage` (keys: `access_token`, `refresh_token`).
    *   **Interceptors:** Axios request interceptor injects the token in the `Authorization: Bearer <token>` header, and a response interceptor automatically handles refreshes on HTTP 401.
