import { api } from "./api";

export interface Product {
  id: number;
  name: string;
  price: number;
  cost_price: number;
  stock: number;
  min_stock: number;
  margin?: number;
  is_low_stock?: boolean;
}

export interface ProductPage {
  items: Product[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export async function fetchProducts(page = 1, pageSize = 25, q = "") {
  const { data } = await api.get<ProductPage | Product[]>("/inventory/products", {
    params: { page, page_size: pageSize, q },
  });
  if (Array.isArray(data)) {
    return { items: data, total: data.length, page: 1, page_size: data.length, total_pages: 1 };
  }
  return data;
}

export async function createProduct(payload: Omit<Product, "id">) {
  const { data } = await api.post("/inventory/products", payload);
  return data;
}

export async function updateProduct(id: number, payload: Omit<Product, "id">) {
  const { data } = await api.put(`/inventory/products/${id}`, payload);
  return data;
}

export async function deleteProduct(id: number) {
  await api.delete(`/inventory/products/${id}`);
}

export async function updateStock(id: number, stock: number) {
  const { data } = await api.patch(`/inventory/products/${id}/stock`, null, { params: { stock } });
  return data;
}

export async function fetchIncomingTransfers() {
  const { data } = await api.get("/inventory/transfers/incoming");
  return data;
}

export async function fetchOutgoingTransfers() {
  const { data } = await api.get("/inventory/transfers/outgoing");
  return data;
}

export async function fetchTransferDestinations() {
  const { data } = await api.get("/inventory/transfers/destinations");
  return data as { id: number; name: string; slug?: string }[];
}

export async function fetchTransferCapabilities() {
  const { data } = await api.get("/inventory/transfers/capabilities");
  return data as { can_request: boolean; can_approve: boolean; can_view_history: boolean };
}

export async function fetchTransferHistory(limit = 40) {
  const { data } = await api.get("/inventory/transfers/history", { params: { limit } });
  return data;
}

export async function requestTransfer(payload: {
  to_organization_id: number;
  lines: { product_id: number; quantity: number }[];
  note?: string;
}) {
  const { data } = await api.post("/inventory/transfers", payload);
  return data;
}

export async function approveTransfer(transferId: number) {
  const { data } = await api.post(`/inventory/transfers/${transferId}/approve`);
  return data;
}

export async function rejectTransfer(transferId: number) {
  const { data } = await api.post(`/inventory/transfers/${transferId}/reject`);
  return data;
}

export async function cancelTransfer(transferId: number) {
  const { data } = await api.post(`/inventory/transfers/${transferId}/cancel`);
  return data;
}
