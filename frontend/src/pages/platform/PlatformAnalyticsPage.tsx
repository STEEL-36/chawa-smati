import { useQuery } from "@tanstack/react-query";
import { Box, Grid, Typography } from "@mui/material";
import StatCard from "@/components/platform/StatCard";
import SimpleBarChart from "@/components/platform/SimpleBarChart";
import PlatformQueryGuard from "@/components/platform/PlatformQueryGuard";
import { fetchPlatformAnalytics } from "@/services/platformApi";

type AnalyticsData = {
  growth_rate?: number;
  churn_rate?: number;
  retention_rate?: number;
  tenant_trend?: { month: string; new_tenants: number }[];
  revenue_trend?: { month: string; revenue: number }[];
  most_used_modules?: { module: string; count: number }[];
};

export default function PlatformAnalyticsPage() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["platform", "analytics"],
    queryFn: fetchPlatformAnalytics,
  });

  const a = (data || {}) as AnalyticsData;
  const tenantChart = (a.tenant_trend || []).map((t) => ({ label: t.month.slice(5), value: t.new_tenants }));
  const revenueChart = (a.revenue_trend || []).map((t) => ({ label: t.month.slice(5), value: t.revenue }));
  const moduleChart = (a.most_used_modules || []).slice(0, 6).map((m) => ({ label: m.module, value: m.count }));

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Platform Analytics</Typography>
      <PlatformQueryGuard isLoading={isLoading} isError={isError} error={error as Error}>
        <Grid container spacing={2} sx={{ mb: 3 }}>
          <Grid item xs={6} md={3}><StatCard label="New tenants (this month)" value={a.growth_rate ?? 0} /></Grid>
          <Grid item xs={6} md={3}><StatCard label="Churn rate" value={`${a.churn_rate ?? 0}%`} /></Grid>
          <Grid item xs={6} md={3}><StatCard label="Retention rate" value={`${a.retention_rate ?? 0}%`} /></Grid>
        </Grid>

        <Grid container spacing={3}>
          <Grid item xs={12} md={6}>
            <Typography variant="subtitle2" sx={{ mb: 1 }}>New tenants by month</Typography>
            <SimpleBarChart data={tenantChart} />
          </Grid>
          <Grid item xs={12} md={6}>
            <Typography variant="subtitle2" sx={{ mb: 1 }}>Revenue trend</Typography>
            <SimpleBarChart data={revenueChart} valuePrefix="$" />
          </Grid>
          <Grid item xs={12}>
            <Typography variant="subtitle2" sx={{ mb: 1 }}>Most used modules</Typography>
            <SimpleBarChart data={moduleChart} maxHeight={100} />
          </Grid>
        </Grid>
      </PlatformQueryGuard>
    </Box>
  );
}
