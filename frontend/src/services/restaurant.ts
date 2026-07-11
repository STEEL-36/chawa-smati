import { api } from "./api";

export async function fetchRestaurant() {
  const { data } = await api.get("/restaurant");
  return data;
}

export async function fetchRestaurantMetrics() {
  const { data } = await api.get("/restaurant/metrics");
  return data;
}

/** Product catalog for menu linking — does not require inventory module (Flet parity). */
export async function fetchRestaurantProducts(page = 1, pageSize = 200, q = "") {
  const { data } = await api.get("/restaurant/products", {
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

export async function fetchReadyBoard() {
  const { data } = await api.get("/restaurant/kitchen/ready");
  return data;
}

export async function fetchShiftReport() {
  const { data } = await api.get("/restaurant/shift-report");
  return data;
}

export async function createTable(payload: { name: string; seats?: number; zone?: string }) {
  const { data } = await api.post("/restaurant/tables", payload);
  return data;
}

export async function setTableStatus(tableId: string, status: string) {
  const { data } = await api.patch(`/restaurant/tables/${tableId}/status`, { status });
  return data;
}

export async function updateTableLayout(tableId: string, payload: { map_x?: number; map_y?: number; zone?: string }) {
  const { data } = await api.patch(`/restaurant/tables/${tableId}/layout`, payload);
  return data;
}

export async function closeTable(tableId: string, paymentMethod = "cash") {
  const { data } = await api.post(`/restaurant/tables/${tableId}/close`, { payment_method: paymentMethod });
  return data as {
    invoice_number?: string;
    invoice_status?: string;
    total?: number;
    payment_method?: string;
  };
}

export async function fetchClosePreview(tableId: string) {
  const { data } = await api.get(`/restaurant/tables/${tableId}/close-preview`);
  return data as {
    table_name: string;
    subtotal: number;
    vat_percent: number;
    vat_amount: number;
    total: number;
    unsynced_count: number;
  };
}

export async function syncTableInvoice(tableId: string) {
  const { data } = await api.post(`/restaurant/tables/${tableId}/sync-invoice`);
  return data;
}

export async function getTableLinks(tableId: string) {
  const { data } = await api.get(`/restaurant/tables/${tableId}/links`);
  return data as { order_url: string; qr_url: string; slug: string; legacy_path?: string };
}

export async function placeStaffOrder(payload: {
  table_id: string;
  product_id: number;
  quantity?: number;
  note?: string;
  channel?: string;
  sla_minutes?: number;
}) {
  const { data } = await api.post("/restaurant/orders/staff", payload);
  return data;
}

export async function acceptOrder(orderId: string) {
  const { data } = await api.post(`/restaurant/orders/${orderId}/accept`);
  return data;
}

export async function updateOrderStatus(orderId: string, status: string) {
  const { data } = await api.patch(`/restaurant/orders/${orderId}/status`, { status });
  return data;
}

export async function postTicketSale(ticketId: string) {
  const { data } = await api.post(`/restaurant/tickets/${ticketId}/post-sale`);
  return data as { message?: string; sale_id?: number; posted_to_sales?: boolean };
}

export async function completeOrderAndPostSale(orderId: string) {
  const { data } = await api.post(`/restaurant/orders/${orderId}/complete-and-post-sale`);
  return data as { message?: string; sale_id?: number; posted_to_sales?: boolean };
}

export async function updateTicketStatus(ticketId: string, status: string) {
  const { data } = await api.patch(`/restaurant/tickets/${ticketId}/status`, { status });
  return data;
}

export async function createManualTicket(payload: {
  product_name: string;
  quantity: number;
  unit_price: number;
  station?: string;
  table_id?: string;
  note?: string;
}) {
  const { data } = await api.post("/restaurant/tickets", payload);
  return data;
}

export async function createSettlement(tableId: string, paymentMethod = "cash") {
  const { data } = await api.post(`/restaurant/tables/${tableId}/settlement-tickets`, { payment_method: paymentMethod });
  return data;
}

export async function approveSettlement(ticketId: string) {
  const { data } = await api.post(`/restaurant/settlement-tickets/${ticketId}/approve`);
  return data;
}

export async function clearTableTickets(tableId: string) {
  const { data } = await api.post(`/restaurant/tables/${tableId}/clear-tickets`);
  return data;
}

export async function addServedItem(payload: {
  name: string;
  price: number;
  station?: string;
  image_url?: string;
  inventory_product_id?: number | null;
}) {
  const { data } = await api.post("/restaurant/served-items", payload);
  return data;
}

export async function updateServedItem(itemId: number, payload: Record<string, unknown>) {
  const { data } = await api.patch(`/restaurant/served-items/${itemId}`, payload);
  return data;
}

export async function deleteServedItem(itemId: number) {
  await api.delete(`/restaurant/served-items/${itemId}`);
}

export async function addToDayMenu(productId: number) {
  const { data } = await api.post("/restaurant/day-menu/items", { product_id: productId });
  return data;
}

export async function clearDayMenu() {
  const { data } = await api.delete("/restaurant/day-menu");
  return data;
}

export function exportShiftCsv(
  report: Record<string, unknown>,
  cash?: { opening?: number; paid_out?: number; actual?: number; manager_note?: string },
) {
  const opening = Number(cash?.opening ?? 0);
  const paidOut = Number(cash?.paid_out ?? 0);
  const actual = Number(cash?.actual ?? 0);
  const gross = Number(report.shift_sales_total ?? 0);
  const expectedCash = opening - paidOut + gross;
  const variance = actual - expectedCash;
  const rows = [
    ["Metric", "Value"],
    ["Gross Sales", String(gross)],
    ["Open tables", String(report.open_tables ?? 0)],
    ["Kitchen tickets", String(report.open_tickets ?? 0)],
    ["QR orders", String(report.pending_qr_orders ?? 0)],
    ["Shift sales", String(report.shift_sales_total ?? 0)],
    ["Approved settlements", String(report.approved_settlements ?? 0)],
    [],
    ["Cash Reconciliation", ""],
    ["Opening Cash", String(opening)],
    ["Paid Out", String(paidOut)],
    ["Expected Cash", String(expectedCash)],
    ["Actual Cash", String(actual)],
    ["Variance", String(variance)],
    ["Manager Note", cash?.manager_note ?? ""],
  ];
  const methods = report.sales_by_method as Record<string, number> | undefined;
  if (methods) {
    Object.entries(methods).forEach(([k, v]) => rows.push([`Sales (${k})`, String(v)]));
  }
  const csv = rows.map((r) => r.join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `shift-report-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}
