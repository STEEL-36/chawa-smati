import { api } from "./api";

export interface UploadSession {
  id: number;
  token: string;
  file_name: string;
  status: string;
  public_url?: string;
  upload?: {
    mode: string;
    method?: string;
    url: string;
    headers?: Record<string, string>;
    part_size?: number;
    parts?: { url: string; part_number: number }[];
  };
}

export async function createUploadSession(
  file: File,
  category = "document",
  metadata?: Record<string, unknown>,
) {
  const { data } = await api.post<UploadSession>("/uploads/sessions", {
    file_name: file.name,
    size_bytes: file.size,
    category,
    metadata,
  });
  return data;
}

export async function completeUpload(sessionId: number, token: string, parts?: { part_number: number; etag: string }[]) {
  const { data } = await api.post(`/uploads/session/${sessionId}/complete`, { token, parts });
  return data;
}

export async function uploadFile(file: File, category = "document"): Promise<UploadSession> {
  const session = await createUploadSession(file, category);
  const upload = session.upload;
  if (!upload?.url) throw new Error("No upload URL returned");

  if (upload.mode === "multipart" && upload.parts?.length) {
    const parts: { part_number: number; etag: string }[] = [];
    const partSize = upload.part_size || file.size;
    let partNum = 1;
    for (let offset = 0; offset < file.size; offset += partSize) {
      const chunk = file.slice(offset, offset + partSize);
      const part = upload.parts[partNum - 1];
      const res = await fetch(part.url, { method: "PUT", body: chunk });
      if (!res.ok) throw new Error(`Upload part ${partNum} failed`);
      const etag = (res.headers.get("ETag") || res.headers.get("etag") || `"${partNum}"`).replace(/"/g, "");
      parts.push({ part_number: partNum, etag });
      partNum++;
    }
    return completeUpload(session.id, session.token, parts);
  }

  const headers = { ...(upload.headers || {}) };
  if (!headers["Content-Type"] && file.type) headers["Content-Type"] = file.type;
  const res = await fetch(upload.url, { method: upload.method || "PUT", body: file, headers });
  if (!res.ok) throw new Error(`Upload failed (${res.status})`);
  return completeUpload(session.id, session.token);
}
