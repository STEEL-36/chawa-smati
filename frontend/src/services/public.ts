import axios from "axios";

const API_BASE = import.meta.env.VITE_API_URL || "/api/v1";
const publicApi = axios.create({ baseURL: API_BASE });

export interface PublicMenu {
  menu: Array<{ id?: number; name?: string; price?: number }>;
  branding?: Record<string, string>;
  table_slug: string;
  table_id?: string;
  table_name?: string;
}

export async function fetchPublicMenu(orgId: string, tableSlug: string, token: string, exp: string) {
  const { data } = await publicApi.get<PublicMenu>(`/public/restaurant/${orgId}/${tableSlug}/menu`, {
    params: { token, exp },
  });
  return data;
}

export async function placePublicOrder(
  orgId: string,
  tableSlug: string,
  token: string,
  exp: string,
  payload: { items: { item_id: number; name: string; quantity: number; unit_price: number }[]; customer_name?: string; note?: string },
) {
  const { data } = await publicApi.post(`/public/restaurant/${orgId}/${tableSlug}/orders`, payload, {
    params: { token, exp },
  });
  return data;
}

export async function fetchPublicOrders(orgId: string, tableSlug: string, token: string, exp: string) {
  const { data } = await publicApi.get(`/public/restaurant/${orgId}/${tableSlug}/orders`, {
    params: { token, exp },
  });
  return data;
}
