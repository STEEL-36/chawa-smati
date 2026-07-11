import { api } from "./api";

export async function fetchMyDocuments() {
  const { data } = await api.get("/documents/staff", { params: { mine: true } });
  return data;
}

export async function fetchInboxDocuments() {
  const { data } = await api.get("/documents/inbox");
  return data;
}

export async function fetchLetterTemplates() {
  const { data } = await api.get("/documents/templates");
  return data;
}

export async function acknowledgeDocument(docId: number) {
  const { data } = await api.post(`/documents/staff/${docId}/acknowledge`);
  return data;
}

export async function archiveDocument(docId: number) {
  const { data } = await api.post(`/documents/staff/${docId}/archive`);
  return data;
}

export async function downloadStaffDocument(docId: number) {
  const { data } = await api.get(`/documents/staff/${docId}/download`, { responseType: "blob" });
  return data as Blob;
}

export async function deleteStaffDocument(docId: number) {
  const { data } = await api.delete(`/documents/staff/${docId}`);
  return data;
}

export async function deleteLetterTemplate(templateId: number) {
  const { data } = await api.delete(`/documents/templates/${templateId}`);
  return data;
}

export async function downloadLetterTemplate(templateId: number) {
  const { data } = await api.get(`/documents/templates/${templateId}/download`, { responseType: "blob" });
  return data as Blob;
}

export async function registerStaffDocument(payload: {
  session_id: number;
  token: string;
  title: string;
  doc_type?: string;
  notes?: string;
  recipient_role?: string;
}) {
  const { data } = await api.post("/documents/staff/from-session", payload);
  return data;
}

export async function registerLetterTemplate(payload: {
  session_id: number;
  token: string;
  title: string;
  department?: string;
  template_type?: string;
  notes?: string;
}) {
  const { data } = await api.post("/documents/templates/from-session", payload);
  return data;
}

/** @deprecated Claim routing lives under Settings — kept for API inventory only. */
export async function fetchClaimRouting() {
  const { data } = await api.get("/documents/claim-routing");
  return data;
}
