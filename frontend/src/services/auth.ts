import { api } from "./api";

export interface LoginPayload {
  email: string;
  password: string;
  mfa_code?: string;
}

export async function login(payload: LoginPayload) {
  const { data } = await api.post("/auth/login", payload);
  localStorage.setItem("access_token", data.tokens.access_token);
  localStorage.setItem("refresh_token", data.tokens.refresh_token);
  return data;
}

export async function register(payload: {
  full_name: string;
  email: string;
  password: string;
  confirm: string;
}) {
  const { data } = await api.post("/auth/register", payload);
  localStorage.setItem("access_token", data.tokens.access_token);
  localStorage.setItem("refresh_token", data.tokens.refresh_token);
  return data;
}

export async function fetchMe() {
  const { data } = await api.get("/auth/me");
  return data;
}

export async function logout() {
  try {
    await api.post("/auth/logout");
  } finally {
    localStorage.clear();
  }
}

export async function createWorkspace(payload: Record<string, unknown>) {
  const { data } = await api.post("/auth/workspace", payload);
  return data;
}

export async function switchOrganization(organization_id: number) {
  const { data } = await api.post("/auth/switch-organization", { organization_id });
  localStorage.setItem("access_token", data.tokens.access_token);
  localStorage.setItem("refresh_token", data.tokens.refresh_token);
  return data;
}

export async function forgotPassword(email: string) {
  const { data } = await api.post<{ message: string; reset_token?: string }>("/auth/forgot-password", { email });
  return data;
}

export async function resetPassword(payload: { token: string; password: string; confirm: string }) {
  const { data } = await api.post("/auth/reset-password", payload);
  return data;
}
