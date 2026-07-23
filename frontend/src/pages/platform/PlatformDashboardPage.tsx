import { useQuery } from "@tanstack/react-query";
import { Alert, Box, Card, CardContent, Chip, CircularProgress, Grid, Stack, Typography } from "@mui/material";
import { fetchPlatformDashboard } from "@/services/platformApi";
import StatCard from "@/components/platform/StatCard";

function fmtBytes(n?: number) {
  if (!n) return "0 B";
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}

type DashboardData = {
  tenants?: Record<string, number>;
  users?: Record<string, number>;
  revenue?: Record<string, number>;
  system_health?: Record<string, string | number>;
  recent_activity?: { action: string; created_at?: string }[];
  pending_renewals?: number;
  failed_logins_7d?: number;
  storage_bytes?: number;
};

export default function PlatformDashboardPage() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["platform", "dashboard"],
    queryFn: fetchPlatformDashboard,
  });

  if (isLoading) {
    return (
      <Stack direction="row" spacing={1} alignItems="center" sx={{ py: 2 }}>
        <CircularProgress size={20} />
        <Typography>Loading…</Typography>
      </Stack>
    );
  }

  if (isError) {
    const msg =
      (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      || (error as Error)?.message
      || "Failed to load dashboard.";
    return <Alert severity="error">{String(msg)}</Alert>;
  }

  const d = (data ?? {}) as DashboardData;
  const tenants = d.tenants ?? {};
  const users = d.users ?? {};
  const revenue = d.revenue ?? {};
  const health = d.system_health ?? {};
  const recent = d.recent_activity ?? [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 1 }}>Platform Command Center</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
        Real-time overview of the TibaERP ecosystem
      </Typography>

      <Typography variant="subtitle2" sx={{ mb: 1 }}>Tenants</Typography>
      <Grid container spacing={2} sx={{ mb: 3 }}>
        {[
          ["Total Tenants", tenants.total],
          ["Active", tenants.active, "success"],
          ["Trial", tenants.trial],
          ["Suspended", tenants.suspended, "warning"],
          ["Expired", tenants.expired, "error"],
          ["Locked", tenants.locked, "warning"],
        ].map(([label, value, color]) => (
          <Grid item xs={6} sm={4} md={2} key={String(label)}>
            <StatCard label={String(label)} value={value ?? 0} color={color as "default" | undefined} />
          </Grid>
        ))}
      </Grid>

      <Typography variant="subtitle2" sx={{ mb: 1 }}>Users & Revenue</Typography>
      <Grid container spacing={2} sx={{ mb: 3 }}>
        <Grid item xs={6} sm={4} md={3}><StatCard label="Total Users" value={users.total ?? 0} /></Grid>
        <Grid item xs={6} sm={4} md={3}><StatCard label="Active Today" value={users.active_today ?? 0} color="success" /></Grid>
        <Grid item xs={6} sm={4} md={3}><StatCard label="Monthly Revenue" value={`$${(revenue.monthly ?? 0).toFixed(0)}`} /></Grid>
        <Grid item xs={6} sm={4} md={3}><StatCard label="Annual (est.)" value={`$${(revenue.annual_estimated ?? 0).toFixed(0)}`} /></Grid>
        <Grid item xs={6} sm={4} md={3}><StatCard label="Pending Renewals" value={d.pending_renewals ?? 0} color="warning" /></Grid>
        <Grid item xs={6} sm={4} md={3}><StatCard label="Failed Logins (7d)" value={d.failed_logins_7d ?? 0} color="error" /></Grid>
      </Grid>

      <Typography variant="subtitle2" sx={{ mb: 1 }}>System Health</Typography>
      <Grid container spacing={2} sx={{ mb: 3 }}>
        <Grid item xs={6} sm={3}><StatCard label="API" value={String(health.api || "—")} color={health.api === "ok" ? "success" : "error"} /></Grid>
        <Grid item xs={6} sm={3}><StatCard label="Database" value={String(health.database || "—")} color={health.database === "ok" ? "success" : "error"} /></Grid>
        <Grid item xs={6} sm={3}><StatCard label="Frontend" value={String(health.frontend || "—")} color="success" /></Grid>
        <Grid item xs={6} sm={3}><StatCard label="Storage Usage" value={`${health.storage_percent ?? 0}%`} hint={fmtBytes(d.storage_bytes)} /></Grid>
      </Grid>

      <Card>
        <CardContent>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>Recent Platform Activity</Typography>
          <Stack spacing={0.5}>
            {recent.length === 0 && <Typography variant="body2" color="text.secondary">No recent activity</Typography>}
            {recent.slice(0, 8).map((a, i) => (
              <Stack key={i} direction="row" spacing={1} alignItems="center">
                <Chip size="small" label={a.action} />
                <Typography variant="caption" color="text.secondary">{a.created_at || ""}</Typography>
              </Stack>
            ))}
          </Stack>
        </CardContent>
      </Card>
    </Box>
  );
}
