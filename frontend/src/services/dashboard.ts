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
