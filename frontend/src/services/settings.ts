import { api } from "./api";

export async function fetchBranding() {
  const { data } = await api.get("/settings/branding");
  return data;
}

export async function fetchProfile() {
  const { data } = await api.get("/settings/profile");
  return data;
}

export async function saveBranding(payload: Record<string, unknown>) {
  const { data } = await api.put("/settings/branding", payload);
  return data;
}

export async function saveProfile(payload: Record<string, unknown>) {
  const { data } = await api.put("/settings/profile", payload);
  return data;
}

export type CompanyLogo = {
  id?: number;
  organization_id?: number;
  file_name?: string;
  stored_path?: string;
  preview_url?: string;
  created_at?: string;
};

export async function fetchLogo(): Promise<CompanyLogo> {
  const { data } = await api.get<CompanyLogo>("/settings/logo");
  return data || {};
}

export async function saveLogoFromSession(sessionId: number, token: string): Promise<CompanyLogo> {
  const { data } = await api.post<CompanyLogo>("/settings/logo/from-session", {
    session_id: sessionId,
    token,
  });
  return data || {};
}

export async function fetchClaimRouting() {
  const { data } = await api.get("/settings/claim-routing");
  return data;
}

export async function setClaimRouting(fromRole: string, toRole: string) {
  const { data } = await api.post("/settings/claim-routing", { from_role: fromRole, to_role: toRole });
  return data;
}

export async function fetchMfaStatus() {
  const { data } = await api.get("/auth/mfa/status");
  return data;
}

export async function disableMfa(password: string, code: string) {
  const { data } = await api.post("/auth/mfa/disable", { password, code });
  return data;
}
