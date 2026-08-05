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
  product_type?: "storable" | "service" | string;
  stock_bucket?: "sales" | "materials" | string;
  service_definition?: ServiceDefinition;
}

export type ServiceDefinition = {
  required_materials?: Array<{ product_id: number; qty: number }>;
  optional_materials?: Array<{ product_id: number; qty: number }>;
  estimated_labour_hours?: number | null;
  estimated_duration_minutes?: number | null;
  suggested_technician_ids?: number[];
  tax_profile?: string | null;
};

export interface ProductPage {
  items: Product[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface TransferCapabilities {
  can_request_stock?: boolean;
  can_transfer_inventory?: boolean;
  can_receive_transfers?: boolean;
  can_view_reports?: boolean;
  can_request?: boolean;
  can_approve?: boolean;
  can_view_history?: boolean;
}

export interface TransferRequest {
  id: number;
  token?: string | null;
  status: string;
  transfer_mode?: string;
  branch?: string;
  notes?: string;
  expires_at?: string | null;
  requesting_name?: string;
  supplying_name?: string;
  receiving_business_name?: string;
  supplying_business_name?: string;
  summary?: string;
  qr_url?: string;
  items?: {
    id: number;
    product_name: string;
    requested_quantity: number;
    dispatched_quantity: number;
    received_quantity: number;
    requested_product_id?: number | null;
    from_product_id?: number | null;
  }[];
}

export async function fetchProducts(
  page = 1,
  pageSize = 25,
  q = "",
  stockBucket?: "sales" | "materials" | string,
  productType?: "storable" | "service" | string,
) {
  const { data } = await api.get<ProductPage | Product[]>("/inventory/products", {
    params: {
      page,
      page_size: pageSize,
      q,
      ...(stockBucket ? { stock_bucket: stockBucket } : {}),
      ...(productType ? { product_type: productType } : {}),
    },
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

export async function updateProductPricing(
  id: number,
  payload: { price: number; cost_price?: number },
) {
  const { data } = await api.patch(`/inventory/products/${id}/pricing`, payload);
  return data;
}

export async function fetchServiceDefinition(id: number) {
  const { data } = await api.get<ServiceDefinition>(`/inventory/products/${id}/service-definition`);
  return data;
}

export async function saveServiceDefinition(id: number, payload: ServiceDefinition) {
  const { data } = await api.put<ServiceDefinition>(`/inventory/products/${id}/service-definition`, payload);
  return data;
}

export async function fetchIncomingTransfers() {
  const { data } = await api.get("/inventory/transfers/incoming");
  return data as TransferRequest[];
}

export async function fetchOutgoingTransfers() {
  const { data } = await api.get("/inventory/transfers/outgoing");
  return data as TransferRequest[];
}

export async function fetchTransferCapabilities() {
  const { data } = await api.get("/inventory/transfers/capabilities");
  return data as TransferCapabilities;
}

export async function fetchTransferHistory(limit = 40) {
  const { data } = await api.get("/inventory/transfers/history", { params: { limit } });
  return data as { legacy?: Record<string, unknown>[]; token_transfers?: TransferRequest[] };
}

export async function fetchTransferReports(reportType = "all", limit = 100) {
  const { data } = await api.get("/inventory/transfers/reports", { params: { report_type: reportType, limit } });
  return data as TransferRequest[];
}

export async function createStockRequest(payload: {
  lines: { product_id?: number; product_name?: string; quantity: number }[];
  notes?: string;
  branch?: string;
  transfer_mode?: string;
}) {
  const { data } = await api.post("/inventory/transfers/requests", payload);
  return data as TransferRequest;
}

export async function generateTransferToken(requestId: number) {
  const { data } = await api.post(`/inventory/transfers/requests/${requestId}/token`);
  return data as TransferRequest;
}

export async function validateTransferToken(token: string) {
  const { data } = await api.post("/inventory/transfers/token/validate", { token });
  return data as TransferRequest;
}

export async function validateReceiveToken(token: string) {
  const { data } = await api.post("/inventory/transfers/token/validate-receive", { token });
  return data as TransferRequest;
}

export async function dispatchTransfer(requestId: number, payload: {
  lines: { item_id: number; quantity: number; from_product_id: number }[];
  transfer_mode?: string;
}) {
  const { data } = await api.post(`/inventory/transfers/requests/${requestId}/dispatch`, payload);
  return data as TransferRequest;
}

export async function receiveTransfer(requestId: number, payload?: {
  lines?: { item_id: number; quantity: number }[];
  action?: string;
}) {
  const { data } = await api.post(`/inventory/transfers/requests/${requestId}/receive`, payload || {});
  return data as TransferRequest;
}

export async function cancelTokenRequest(requestId: number) {
  const { data } = await api.post(`/inventory/transfers/requests/${requestId}/cancel`);
  return data as TransferRequest;
}

// Legacy endpoints (historical records only)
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
