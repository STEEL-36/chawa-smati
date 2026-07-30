import { api } from "./api";

export interface InvoiceLine {
  id?: number;
  product_id?: number;
  product_name?: string;
  description?: string;
  quantity: number;
  unit_price: number;
  line_total?: number;
}

export interface Invoice {
  id: number;
  invoice_number: string;
  customer_name: string;
  customer_email?: string;
  customer_address?: string;
  notes?: string;
  status: string;
  total?: number;
  subtotal?: number;
  vat_percent?: number;
  vat_amount?: number;
  discount_percent?: number;
  discount_amount?: number;
  net_subtotal?: number;
  created_at?: string;
  due_date?: string;
  lines?: InvoiceLine[];
  pdf_path?: string;
  affects_business?: boolean;
  public_id?: string;
}

export interface InvoicePage {
  items: Invoice[];
  total: number;
  page: number;
  page_size: number;
}

export async function fetchInvoices(page = 1, pageSize = 25, q = "", status = "") {
  const { data } = await api.get<InvoicePage>("/invoices", {
    params: { page, page_size: pageSize, q, status },
  });
  return data;
}

export async function fetchInvoice(id: number) {
  const { data } = await api.get<Invoice>(`/invoices/${id}`);
  return data;
}

/** Product catalog for invoice lines — does not require inventory module (Flet parity). */
export async function fetchInvoiceProducts(page = 1, pageSize = 25, q = "") {
  const { data } = await api.get("/invoices/products", {
    params: { page, page_size: pageSize, q },
  });
  if (Array.isArray(data)) {
    return { items: data, total: data.length, page: 1, page_size: data.length, total_pages: 1 };
  }
  return data as {
    items: { id: number; name: string; price: number; stock: number }[];
    total: number;
    page: number;
    page_size: number;
    total_pages: number;
  };
}

export async function createInvoice(payload: {
  customer_name: string;
  customer_email?: string;
  customer_phone?: string;
  customer_address?: string;
  notes?: string;
  due_date?: string;
  vat_percent?: number;
  discount_percent?: number;
  affects_business?: boolean;
}) {
  const { data } = await api.post<Invoice>("/invoices", payload);
  return data;
}

export async function updateInvoiceDraftSettings(
  invoiceId: number,
  payload: { vat_percent?: number; discount_percent?: number; affects_business?: boolean },
) {
  const { data } = await api.patch(`/invoices/${invoiceId}/draft-settings`, payload);
  return data;
}

export async function addInvoiceLine(invoiceId: number, payload: {
  product_id: number;
  product_name?: string;
  quantity: number;
  unit_price?: number;
  description?: string;
}) {
  const { data } = await api.post(`/invoices/${invoiceId}/lines`, payload);
  return data;
}

export async function removeInvoiceLine(invoiceId: number, lineId: number) {
  const { data } = await api.delete(`/invoices/${invoiceId}/lines/${lineId}`);
  return data;
}

export async function confirmInvoice(id: number) {
  const { data } = await api.post(`/invoices/${id}/confirm`);
  return data;
}

export async function markInvoicePaid(id: number) {
  const { data } = await api.post(`/invoices/${id}/paid`);
  return data;
}

export async function cancelInvoice(id: number) {
  const { data } = await api.post(`/invoices/${id}/cancel`);
  return data;
}

export async function deleteInvoice(id: number) {
  const { data } = await api.delete(`/invoices/${id}`);
  return data;
}

export async function exportInvoicePdf(id: number) {
  const { data } = await api.post<{ path?: string; async?: boolean; invoice?: Invoice }>(`/invoices/${id}/pdf`);
  return data;
}

/** Flet parity: download PDF bytes for save / print. */
export async function downloadInvoicePdfBlob(id: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/invoices/${id}/pdf/download`, {
    responseType: "blob",
  });
  if (!(data instanceof Blob) || data.size < 8) {
    throw new Error("Invoice PDF was empty or unavailable. Try Generate PDF again.");
  }
  // Guard against JSON error payloads returned as blobs
  if (data.type && data.type.includes("application/json")) {
    const text = await data.text();
    let detail = text;
    try {
      detail = JSON.parse(text)?.detail || text;
    } catch { /* keep raw */ }
    throw new Error(String(detail || "Invoice PDF download failed."));
  }
  return data;
}

export function triggerPdfDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename.replace(/[\\/:*?"<>|]+/g, "-");
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  // Chrome can save a 0-byte file if the object URL is revoked synchronously.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function openPdfForPrint(blob: Blob) {
  const url = URL.createObjectURL(blob);
  const w = window.open(url, "_blank");
  if (w) {
    w.addEventListener("load", () => {
      try { w.print(); } catch { /* user can print manually */ }
    });
  }
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
