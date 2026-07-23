import axios from "axios";

const API_BASE = import.meta.env.VITE_API_URL || "/api/v1";

export const platformApi = axios.create({
  baseURL: API_BASE,
  headers: { "Content-Type": "application/json" },
  timeout: 15000,
});

platformApi.interceptors.request.use((config) => {
  const token = localStorage.getItem("platform_access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

platformApi.interceptors.response.use(
  (r) => r,
  async (error) => {
    if (error.response?.status === 401) {
      const refresh = localStorage.getItem("platform_refresh_token");
      if (refresh && !error.config._retry) {
        error.config._retry = true;
        try {
          const { data } = await axios.post(
            `${API_BASE}/platform/auth/refresh`,
            { refresh_token: refresh },
            { timeout: 15000 },
          );
          localStorage.setItem("platform_access_token", data.access_token);
          localStorage.setItem("platform_refresh_token", data.refresh_token);
          error.config.headers.Authorization = `Bearer ${data.access_token}`;
          return platformApi(error.config);
        } catch {
          localStorage.removeItem("platform_access_token");
          localStorage.removeItem("platform_refresh_token");
          window.location.href = "/platform/login";
        }
      }
    }
    return Promise.reject(error);
  }
);

export async function platformLogin(payload: { email: string; password: string; mfa_code?: string }) {
  const { data } = await platformApi.post("/platform/auth/login", payload);
  localStorage.setItem("platform_access_token", data.access_token);
  localStorage.setItem("platform_refresh_token", data.refresh_token);
  return data;
}

export async function platformFetchMe() {
  const { data } = await platformApi.get("/platform/auth/me");
  return data;
}

export async function platformLogout() {
  try {
    await platformApi.post("/platform/auth/logout");
  } finally {
    localStorage.removeItem("platform_access_token");
    localStorage.removeItem("platform_refresh_token");
  }
}

// Dashboard
export async function fetchPlatformDashboard() {
  const { data } = await platformApi.get("/platform/dashboard");
  return data;
}

// Tenants
export async function fetchPlatformTenants(params?: Record<string, string | number>) {
  const { data } = await platformApi.get("/platform/tenants", { params });
  return data;
}

export async function fetchPlatformTenant(id: number) {
  const { data } = await platformApi.get(`/platform/tenants/${id}`);
  return data;
}

export async function createPlatformTenant(payload: {
  business_name: string;
  admin_email: string;
  admin_password: string;
  admin_name: string;
  plan_code?: string;
}) {
  const { data } = await platformApi.post("/platform/tenants", payload);
  return data;
}

export async function updateTenantStatus(id: number, status: string) {
  const { data } = await platformApi.patch(`/platform/tenants/${id}/status`, { status });
  return data;
}

export async function updateTenantPlan(id: number, plan_id: number) {
  const { data } = await platformApi.patch(`/platform/tenants/${id}/plan`, { plan_id });
  return data;
}

export async function lockTenant(id: number, locked: boolean) {
  const { data } = await platformApi.patch(`/platform/tenants/${id}/lock`, { locked });
  return data;
}

export async function deleteTenant(id: number) {
  const { data } = await platformApi.delete(`/platform/tenants/${id}`);
  return data;
}

export async function resetTenantAdminPassword(id: number, new_password: string) {
  const { data } = await platformApi.post(`/platform/tenants/${id}/reset-admin-password`, { new_password });
  return data;
}

export async function fetchTenantAudit(id: number, limit = 100) {
  const { data } = await platformApi.get(`/platform/tenants/${id}/audit`, { params: { limit } });
  return data;
}

// Users
export async function fetchPlatformUsers(params?: Record<string, string | number | boolean>) {
  const { data } = await platformApi.get("/platform/users", { params });
  return data;
}

export async function resetPlatformUserPassword(userId: number, new_password: string) {
  const { data } = await platformApi.post(`/platform/users/${userId}/reset-password`, { new_password });
  return data;
}

export async function deactivatePlatformUser(userId: number) {
  const { data } = await platformApi.post(`/platform/users/${userId}/deactivate`);
  return data;
}

export async function enablePlatformUser(userId: number) {
  const { data } = await platformApi.post(`/platform/users/${userId}/enable`);
  return data;
}

export async function forceLogoutPlatformUser(userId: number) {
  const { data } = await platformApi.post(`/platform/users/${userId}/force-logout`);
  return data;
}

export async function fetchUserLoginHistory(userId: number, limit = 50) {
  const { data } = await platformApi.get(`/platform/users/${userId}/login-history`, { params: { limit } });
  return data;
}

// Plans & modules
export async function fetchPlatformPlans() {
  const { data } = await platformApi.get("/platform/plans");
  return data;
}

export async function fetchModuleCatalog() {
  const { data } = await platformApi.get("/platform/modules");
  return data;
}

export async function createPlatformPlan(payload: Record<string, unknown>) {
  const { data } = await platformApi.post("/platform/plans", payload);
  return data;
}

export async function updatePlatformPlan(planId: number, payload: Record<string, unknown>) {
  const { data } = await platformApi.patch(`/platform/plans/${planId}`, payload);
  return data;
}

export async function deletePlatformPlan(planId: number) {
  const { data } = await platformApi.delete(`/platform/plans/${planId}`);
  return data;
}

// Billing
export async function fetchPlatformBilling() {
  const { data } = await platformApi.get("/platform/billing");
  return data;
}

export async function fetchBillingSummary() {
  const { data } = await platformApi.get("/platform/billing/summary");
  return data;
}

export async function createPayment(payload: {
  subscription_id: number;
  amount: number;
  currency?: string;
  notes?: string;
}) {
  const { data } = await platformApi.post("/platform/billing/payments", payload);
  return data;
}

export async function approvePayment(paymentId: number) {
  const { data } = await platformApi.post(`/platform/billing/payments/${paymentId}/approve`);
  return data;
}

export async function extendSubscription(subscriptionId: number, days: number) {
  const { data } = await platformApi.post(`/platform/billing/subscriptions/${subscriptionId}/extend`, { days });
  return data;
}

export async function issueCredit(payload: { subscription_id: number; amount: number; notes?: string }) {
  const { data } = await platformApi.post("/platform/billing/credits", payload);
  return data;
}

// Support
export async function fetchPlatformSupport() {
  const { data } = await platformApi.get("/platform/support");
  return data;
}

export async function fetchSupportAuditLogs(limit = 100) {
  const { data } = await platformApi.get("/platform/support/audit-logs", { params: { limit } });
  return data;
}

// Impersonation
export async function impersonateTenant(tenantId: number) {
  const { data } = await platformApi.post(`/platform/tenants/${tenantId}/impersonate`);
  return data;
}

export async function endImpersonation() {
  const { data } = await platformApi.post("/platform/impersonation/end");
  return data;
}

export async function fetchImpersonationSessions(limit = 100) {
  const { data } = await platformApi.get("/platform/impersonation", { params: { limit } });
  return data;
}

// Security
export async function fetchPlatformSecurity() {
  const { data } = await platformApi.get("/platform/security");
  return data;
}

export async function revokePlatformSessions(platformUserId: number) {
  const { data } = await platformApi.post(`/platform/security/users/${platformUserId}/revoke-sessions`);
  return data;
}

// Analytics
export async function fetchPlatformAnalytics() {
  const { data } = await platformApi.get("/platform/analytics");
  return data;
}

// Backups
export async function fetchBackups() {
  const { data } = await platformApi.get("/platform/backups");
  return data;
}

export async function createBackup() {
  const { data } = await platformApi.post("/platform/backups");
  return data;
}

// System
export async function fetchSystemMonitor() {
  const { data } = await platformApi.get("/platform/system");
  return data;
}

// Audit
export async function fetchPlatformAudit(limit = 100, action = "", tenantId?: number) {
  const params: Record<string, string | number> = { limit };
  if (action) params.action = action;
  if (tenantId) params.tenant_id = tenantId;
  const { data } = await platformApi.get("/platform/audit", { params });
  return data;
}
