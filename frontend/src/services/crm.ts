import { api } from "./api";

export async function fetchCrm() {
  const { data } = await api.get("/crm");
  return data;
}

export async function addContact(payload: Record<string, unknown>) {
  const { data } = await api.post("/crm/contacts", payload);
  return data;
}

export async function addOpportunity(payload: Record<string, unknown>) {
  const { data } = await api.post("/crm/opportunities", payload);
  return data;
}

export async function addActivity(payload: Record<string, unknown>) {
  const { data } = await api.post("/crm/activities", payload);
  return data;
}

export async function markActivityDone(activityId: number) {
  const { data } = await api.patch(`/crm/activities/${activityId}/done`);
  return data;
}

export async function exportCrmReport(params: {
  category: string;
  range: string;
  format: string;
}) {
  const { data, headers } = await api.get("/crm/reports/export", {
    params,
    responseType: params.format === "json" ? "json" : "blob",
  });
  if (params.format === "json") return data;
  const blob = data as Blob;
  const cd = String(headers["content-disposition"] || "");
  const match = /filename="?([^"]+)"?/.exec(cd);
  const ext =
    params.format === "word" ? "docx"
      : params.format === "powerpoint" ? "pptx"
        : params.format === "excel" ? "xlsx"
          : params.format === "csv" ? "csv" : "bin";
  const filename = match?.[1] || `crm_report.${ext}`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export async function fetchCrmPresets() {
  const { data } = await api.get("/crm/presets");
  return data as { id: number; name: string; category: string; range: string; format: string }[];
}

export async function saveCrmPreset(payload: {
  name: string; category: string; range: string; format: string;
}) {
  const { data } = await api.post("/crm/presets", payload);
  return data;
}

export async function deleteCrmPreset(id: number) {
  await api.delete(`/crm/presets/${id}`);
}

export async function fetchCrmViewVariants() {
  const { data } = await api.get("/crm/view-variants");
  return data as { id: number; name: string; stage: string; activity: string }[];
}

export async function saveCrmViewVariant(payload: {
  name: string; stage: string; activity: string;
}) {
  const { data } = await api.post("/crm/view-variants", payload);
  return data;
}

export async function deleteCrmViewVariant(id: number) {
  await api.delete(`/crm/view-variants/${id}`);
}
