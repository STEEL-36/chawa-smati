import { useQuery } from "@tanstack/react-query";
import { fetchDashboardSummary } from "@/services/dashboard";

export function useDashboard() {
  return useQuery({
    queryKey: ["dashboard"],
    queryFn: fetchDashboardSummary,
    staleTime: 60_000,
  });
}
