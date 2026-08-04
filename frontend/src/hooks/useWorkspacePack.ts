import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  fetchWorkspaceConfig,
  WorkspaceConfig,
  WorkspaceTerminology,
} from "@/services/settings";

const DEFAULT_TERMS: WorkspaceTerminology = {
  customer: "Customer",
  customer_plural: "Customers",
  job_card: "Job Card",
  job_card_plural: "Job Cards",
  product: "Product",
  product_plural: "Products",
  service: "Service",
  service_plural: "Services",
  inventory: "Inventory",
  technician: "Staff",
  appointment: "Appointment",
  invoice: "Invoice",
  sale: "Sale",
  project: "Project",
  quote: "Quote",
};

/** Resolved Adaptive Workspace pack (retail-identical when unset). */
export function useWorkspacePack() {
  const q = useQuery({
    queryKey: ["settings", "workspace"],
    queryFn: fetchWorkspaceConfig,
    staleTime: 60_000,
  });

  const data = q.data as WorkspaceConfig | undefined;

  const terminology = useMemo(() => {
    const t = { ...DEFAULT_TERMS, ...(data?.terminology || {}) };
    return t;
  }, [data?.terminology]);

  const nav = data?.nav || { hide: [], order_boost: [], labels: {} };
  const dashboard = data?.dashboard || {
    priority: ["margin", "avg_order", "stock", "sales_count", "expenses_count"],
    hide_widgets: [],
    emphasis: "retail",
  };
  const reports = data?.reports || {
    default_focus: "inventory",
    emphasis: ["inventory", "sales", "financial"],
  };
  const workflow = data?.workflow || {};
  const recommendations = data?.recommendations || [];
  const process = data?.process || { enabled: false, stages: [] };

  return {
    ...q,
    config: data,
    mode: String(data?.mode || "retail"),
    industry: data?.industry ?? null,
    inventoryMode: String(data?.inventory_mode || "sales"),
    terminology,
    nav,
    dashboard,
    reports,
    workflow,
    process,
    recommendations,
    term: (key: keyof WorkspaceTerminology, fallback?: string): string =>
      String(terminology[key] || fallback || DEFAULT_TERMS[key] || key),
  };
}
