import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export async function fetchDashboardSummary() {
  const { data } = await api.get("/dashboard/summary");
  return data;
}

export async function fetchLowStock() {
  const { data } = await api.get("/dashboard/low-stock");
  return data;
}

export async function fetchActivity() {
  const { data } = await api.get("/dashboard/activity");
  return data;
}

export async function fetchDashboardSeries() {
  const { data } = await api.get("/dashboard/series");
  return data;
}

export async function fetchInventorySummary() {
  const { data } = await api.get("/dashboard/inventory-summary");
  return data;
}

export async function fetchTopProducts() {
  const { data } = await api.get("/dashboard/top-products");
  return data as { items?: { id: number; name: string; stock: number; price: number }[]; total?: number };
}

export function useDashboardSummary() {
  return useQuery({ queryKey: ["dashboard", "summary"], queryFn: fetchDashboardSummary });
}

export function useLowStock() {
  return useQuery({ queryKey: ["dashboard", "low-stock"], queryFn: fetchLowStock });
}

export function useActivity() {
  return useQuery({ queryKey: ["dashboard", "activity"], queryFn: fetchActivity });
}

export function useDashboardSeries() {
  return useQuery({ queryKey: ["dashboard", "series"], queryFn: fetchDashboardSeries });
}

export function useInventorySummary() {
  return useQuery({ queryKey: ["dashboard", "inventory-summary"], queryFn: fetchInventorySummary });
}

export function useTopProducts() {
  return useQuery({ queryKey: ["dashboard", "top-products"], queryFn: fetchTopProducts });
}

export type FinancialInterval = "day" | "week" | "month" | "year" | "custom";

export interface FinancialReportRow {
  period_start: string;
  period: string;
  revenue: number;
  profit: number;
  expenses: number;
  net: number;
  margin: number;
}

export interface FinancialReport {
  interval: FinancialInterval;
  start: string;
  end: string;
  rows: FinancialReportRow[];
  totals: Omit<FinancialReportRow, "period_start" | "period">;
}

export async function fetchFinancialReport(params: {
  interval: FinancialInterval;
  start?: string;
  end?: string;
  business_line?: "inventory" | "service" | "combined";
}) {
  const { data } = await api.get<FinancialReport>("/dashboard/financial-report", {
    params: {
      interval: params.interval,
      ...(params.start ? { start: params.start } : {}),
      ...(params.end ? { end: params.end } : {}),
      ...(params.business_line ? { business_line: params.business_line } : {}),
    },
  });
  return data;
}

export function useFinancialReport(params: {
  interval: FinancialInterval;
  start?: string;
  end?: string;
  business_line?: "inventory" | "service" | "combined";
}) {
  return useQuery({
    queryKey: [
      "dashboard",
      "financial-report",
      params.interval,
      params.start,
      params.end,
      params.business_line || "combined",
    ],
    queryFn: () => fetchFinancialReport(params),
    enabled: params.interval !== "custom" || Boolean(params.start && params.end),
  });
}
