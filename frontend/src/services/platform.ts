import { api } from "./api";

export type ProcessStage = {
  id: string;
  label: string;
  optional?: boolean;
  description?: string;
  colour?: string;
  icon?: string;
  estimated_duration_minutes?: number | null;
  required_permission?: string | null;
  parallel_group?: string | null;
};

export type EffectiveProcess = {
  key?: string;
  label?: string;
  enabled?: boolean;
  entity?: string;
  stages?: ProcessStage[];
  transitions?: Record<string, string[]>;
  initial_stage?: string | null;
  terminal_stages?: string[];
  checklists?: Record<string, Array<{ id: string; label: string; required?: boolean }>>;
  automations?: Array<Record<string, unknown>>;
  designer?: boolean;
};

export async function fetchPlatformSnapshot() {
  const { data } = await api.get("/platform/snapshot");
  return data as Record<string, unknown>;
}

export async function fetchPlatformCatalog() {
  const { data } = await api.get("/platform/catalog");
  return data;
}

export async function fetchPlatformNamespace(namespace: string) {
  const { data } = await api.get(`/platform/namespaces/${namespace}`);
  return data;
}

export async function savePlatformNamespace(namespace: string, payload: Record<string, unknown>) {
  const { data } = await api.put(`/platform/namespaces/${namespace}`, payload);
  return data;
}

export async function fetchEffectiveProcess() {
  const { data } = await api.get<EffectiveProcess>("/platform/workflow/effective");
  return data;
}

export async function cloneIndustryWorkflow() {
  const { data } = await api.post("/platform/workflow/clone-industry");
  return data;
}

export async function saveWorkflowDefinition(payload: {
  enabled: boolean;
  source: string;
  override?: Record<string, unknown> | null;
}) {
  const { data } = await api.put("/platform/workflow/definition", payload);
  return data;
}

export async function exportProcessBundle() {
  const { data } = await api.get("/platform/marketplace/export");
  return data;
}

export async function importProcessBundle(bundle: Record<string, unknown>, applyWorkspace = true) {
  const { data } = await api.post("/platform/marketplace/import", {
    bundle,
    apply_workspace: applyWorkspace,
  });
  return data;
}

export async function fetchPlatformResources(resourceType?: string) {
  const { data } = await api.get("/platform/resources", {
    params: resourceType ? { resource_type: resourceType } : undefined,
  });
  return data as Array<Record<string, unknown>>;
}

export async function createPlatformResource(payload: {
  name: string;
  resource_type?: string;
  code?: string;
}) {
  const { data } = await api.post("/platform/resources", payload);
  return data;
}

export async function fetchPlatformSchedule(eventType?: string) {
  const { data } = await api.get("/platform/schedule", {
    params: eventType ? { event_type: eventType } : undefined,
  });
  return data as Array<Record<string, unknown>>;
}

export async function createPlatformEvent(payload: Record<string, unknown>) {
  const { data } = await api.post("/platform/schedule", payload);
  return data;
}

export async function fetchPlatformApprovals(status?: string) {
  const { data } = await api.get("/platform/approvals", {
    params: status ? { status } : undefined,
  });
  return data as Array<Record<string, unknown>>;
}

export async function createPlatformApproval(payload: Record<string, unknown>) {
  const { data } = await api.post("/platform/approvals", payload);
  return data;
}

export async function decidePlatformApproval(id: number, decision: string, note = "") {
  const { data } = await api.post(`/platform/approvals/${id}/decide`, { decision, note });
  return data;
}

export async function renderPlatformDocument(kind: string, title = "", context: Record<string, unknown> = {}) {
  const { data } = await api.post(`/platform/documents/render/${kind}`, { title, context });
  return data as { ok: boolean; path?: string; kind: string };
}

export async function fetchPlatformOutbox(limit = 40) {
  const { data } = await api.get("/platform/outbox", { params: { limit } });
  return data as Array<Record<string, unknown>>;
}

export async function runPlatformAutomations(trigger: string, context: Record<string, unknown> = {}) {
  const { data } = await api.post("/platform/automations/run", { trigger, context });
  return data as { results: Array<Record<string, unknown>> };
}

export async function evaluateBusinessRules(context: Record<string, unknown>) {
  const { data } = await api.post("/platform/business-rules/evaluate", { context });
  return data as { matched: Array<Record<string, unknown>> };
}
