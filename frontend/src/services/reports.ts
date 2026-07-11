import { api } from "./api";

export async function fetchReportRuns() {
  const { data } = await api.get("/reports/runs");
  return data;
}

export async function generateReport(family: string, reportType = "summary") {
  const { data } = await api.post("/reports/generate", {
    family,
    report_type: reportType,
    export_format: "csv",
  });
  return data;
}

export async function downloadReport(runId: number, format: "csv" | "xlsx" | "pdf" | "json" = "csv") {
  const ext = format === "xlsx" ? "xlsx" : format === "pdf" ? "pdf" : format === "json" ? "json" : "csv";
  const { data } = await api.get(`/reports/runs/${runId}/export`, {
    params: { format },
    responseType: format === "json" ? "json" : "blob",
  });
  if (format === "json") return data;
  const url = URL.createObjectURL(data as Blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `report_${runId}.${ext}`;
  a.click();
  URL.revokeObjectURL(url);
}

/** Flet Settings show_reports — business engine */
export type BusinessModule = "all" | "operations" | "finance" | "inventory" | "hr" | "documents";
export type BusinessRange = "today" | "7d" | "30d" | "all";
export type BusinessFormat = "excel" | "word" | "powerpoint" | "csv" | "json";

export async function fetchBusinessPreview(params: {
  module?: string;
  range?: string;
  dept?: string;
  page?: number;
  page_size?: number;
}) {
  const { data } = await api.get("/reports/business/preview", { params });
  return data as {
    module: string;
    module_label: string;
    range: string;
    dept: string;
    dept_label: string;
    dept_options: { id: string; name: string }[];
    modules: { id: string; label: string }[];
    is_admin: boolean;
    headers: string[];
    page_rows: (string | number)[][];
    stats: Record<string, unknown>;
    pending: { discounts: number; transfers: number; claims: number; leaves: number };
    page: number;
    page_size: number;
    total: number;
    total_pages: number;
  };
}

export async function exportBusinessReport(payload: {
  module: string;
  range: string;
  dept?: string | null;
  format: string;
  persist?: boolean;
}) {
  const { data, headers } = await api.post("/reports/business/export", payload, {
    responseType: payload.format === "json" ? "json" : "blob",
  });
  if (payload.format === "json") return data;
  const blob = data as Blob;
  const cd = String(headers["content-disposition"] || "");
  const match = /filename="?([^"]+)"?/.exec(cd);
  const filename = match?.[1] || `business_report.${payload.format === "word" ? "docx" : payload.format === "powerpoint" ? "pptx" : payload.format === "excel" ? "xlsx" : "csv"}`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export async function fetchBusinessPresets() {
  const { data } = await api.get("/reports/business/presets");
  return data as { id: string; name: string; module: string; range: string; format: string; dept: string }[];
}

export async function saveBusinessPreset(payload: {
  name: string; module: string; range: string; format: string; dept: string;
}) {
  const { data } = await api.post("/reports/business/presets", payload);
  return data;
}

export async function deleteBusinessPreset(id: string) {
  await api.delete(`/reports/business/presets/${id}`);
}
