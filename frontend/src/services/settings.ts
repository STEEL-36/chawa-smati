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

export type ServicesFlags = {
  catalog: boolean;
  job_cards: boolean;
  appointments: boolean;
  contracts: boolean;
  field_service: boolean;
  recurring: boolean;
  warranty: boolean;
};

export type WorkspaceTerminology = {
  customer?: string;
  customer_plural?: string;
  job_card?: string;
  job_card_plural?: string;
  product?: string;
  product_plural?: string;
  service?: string;
  service_plural?: string;
  inventory?: string;
  technician?: string;
  appointment?: string;
  invoice?: string;
  sale?: string;
  project?: string;
  quote?: string;
  [key: string]: string | undefined;
};

export type WorkspaceConfig = {
  mode: "retail" | "service" | "hybrid" | string;
  industry: string | null;
  inventory_mode: "sales" | "internal" | "none" | string;
  source?: string;
  industry_labels?: Record<string, string>;
  terminology?: WorkspaceTerminology;
  nav?: {
    hide?: string[];
    order_boost?: string[];
    labels?: Record<string, string>;
  };
  dashboard?: {
    priority?: string[];
    hide_widgets?: string[];
    emphasis?: string;
  };
  reports?: {
    default_focus?: string;
    emphasis?: string[];
  };
  workflow?: Record<string, unknown>;
  recommendations?: string[];
  document_types?: string[];
  process?: {
    key?: string;
    label?: string;
    enabled?: boolean;
    entity?: string;
    stages?: Array<{ id: string; label: string; optional?: boolean; description?: string }>;
    transitions?: Record<string, string[]>;
    checklists?: Record<string, Array<{ id: string; label: string; required?: boolean }>>;
    automations?: Array<Record<string, unknown>>;
    documents?: string[];
    dashboard?: { widgets?: string[]; workflow_board?: boolean };
    reports?: { focus?: string; suggested?: string[] };
    crm_stage_labels?: Record<string, string>;
    [key: string]: unknown;
  };
  pack?: Record<string, unknown>;
};

export async function fetchServicesFlags() {
  const { data } = await api.get<ServicesFlags>("/settings/services");
  return data;
}

export async function saveServicesFlags(payload: Partial<ServicesFlags>) {
  const { data } = await api.put<ServicesFlags>("/settings/services", payload);
  return data;
}

export async function fetchWorkspaceConfig() {
  const { data } = await api.get<WorkspaceConfig>("/settings/workspace");
  return data;
}

export async function saveWorkspaceConfig(payload: {
  mode?: string;
  industry?: string | null;
  inventory_mode?: string;
  apply_template?: boolean;
}) {
  const { data } = await api.put<WorkspaceConfig>("/settings/workspace", payload);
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
