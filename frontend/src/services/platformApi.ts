import axios from "axios";

const API_BASE = import.meta.env.VITE_API_URL || "/api/v1";

export const platformApi = axios.create({
  baseURL: API_BASE,
  headers: { "Content-Type": "application/json" },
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
          const { data } = await axios.post(`${API_BASE}/platform/auth/refresh`, {
            refresh_token: refresh,
          });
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

export async function fetchPlatformDashboard() {
  const { data } = await platformApi.get("/platform/dashboard");
  return data;
}

export async function fetchPlatformTenants(params?: Record<string, string | number>) {
  const { data } = await platformApi.get("/platform/tenants", { params });
  return data;
}

export async function fetchPlatformTenant(id: number) {
  const { data } = await platformApi.get(`/platform/tenants/${id}`);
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

export async function fetchPlatformUsers(params?: Record<string, string | number | boolean>) {
  const { data } = await platformApi.get("/platform/users", { params });
  return data;
}

export async function resetPlatformUserPassword(userId: number, new_password: string) {
  const { data } = await platformApi.post(`/platform/users/${userId}/reset-password`, { new_password });
  return data;
}

export async function fetchPlatformPlans() {
  const { data } = await platformApi.get("/platform/plans");
  return data;
}

export async function fetchPlatformBilling() {
  const { data } = await platformApi.get("/platform/billing");
  return data;
}

export async function approvePayment(paymentId: number) {
  const { data } = await platformApi.post(`/platform/billing/payments/${paymentId}/approve`);
  return data;
}

export async function fetchPlatformSupport() {
  const { data } = await platformApi.get("/platform/support");
  return data;
}

export async function fetchPlatformAudit(limit = 100) {
  const { data } = await platformApi.get("/platform/audit", { params: { limit } });
  return data;
}

export async function impersonateTenant(tenantId: number) {
  const { data } = await platformApi.post(`/platform/tenants/${tenantId}/impersonate`);
  return data;
}
