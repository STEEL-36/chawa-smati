import { api } from "./api";

export interface Sale {
  id: number;
  product_name: string;
  quantity: number;
  unit_price: number;
  total_revenue?: number;
  profit?: number;
  created_at?: string;
}

export interface SalePage {
  items: Sale[];
  total: number;
  page: number;
  page_size: number;
}

export async function fetchSales(page = 1, pageSize = 25) {
  const { data } = await api.get<SalePage>("/sales", { params: { page, page_size: pageSize } });
  return data;
}

/** Product catalog for sales form — does not require inventory module (Flet parity). */
export async function fetchSalesProducts(page = 1, pageSize = 25, q = "") {
  const { data } = await api.get("/sales/products", {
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

export async function createSale(product_id: number, quantity: number, unit_price?: number) {
  const { data } = await api.post("/sales", { product_id, quantity, unit_price });
  return data;
}

export async function createDiscountRequest(payload: {
  product_id: number;
  quantity: number;
  requested_price: number;
  discount_percentage?: number;
}) {
  const { data } = await api.post("/sales/discount-requests", payload);
  return data;
}

export async function fetchDiscountRequests() {
  const { data } = await api.get("/sales/discount-requests");
  return data;
}
