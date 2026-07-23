import { useQuery } from "@tanstack/react-query";
import { Alert, Box, Chip, Grid, Stack, Typography } from "@mui/material";
import StatCard from "@/components/platform/StatCard";
import PlatformQueryGuard from "@/components/platform/PlatformQueryGuard";
import { fetchSystemMonitor } from "@/services/platformApi";

export default function PlatformSystemPage() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["platform", "system"],
    queryFn: fetchSystemMonitor,
    refetchInterval: 30000,
  });

  const sys = (data || {}) as {
    cpu_percent?: number;
    ram_percent?: number;
    disk?: { percent_used?: number };
    database?: { status?: string };
    api?: { status?: string };
    frontend?: { status?: string };
    background_jobs?: { pending?: number };
    alerts?: string[];
    checked_at?: string;
  };
  const diskPct = sys.disk?.percent_used ?? 0;

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>System Monitoring</Typography>
      <PlatformQueryGuard isLoading={isLoading} isError={isError} error={error as Error}>
        {(sys.alerts || []).map((a) => (
          <Alert key={a} severity="warning" sx={{ mb: 1 }}>{a}</Alert>
        ))}

        <Grid container spacing={2} sx={{ mb: 2 }}>
          <Grid item xs={6} md={3}><StatCard label="CPU" value={`${sys.cpu_percent ?? 0}%`} /></Grid>
          <Grid item xs={6} md={3}><StatCard label="RAM" value={`${sys.ram_percent ?? 0}%`} /></Grid>
          <Grid item xs={6} md={3}><StatCard label="Disk" value={`${diskPct}%`} /></Grid>
          <Grid item xs={6} md={3}><StatCard label="Pending jobs" value={sys.background_jobs?.pending ?? 0} /></Grid>
        </Grid>

        <Stack direction="row" spacing={2} flexWrap="wrap">
          <Chip label={`Database: ${sys.database?.status || "unknown"}`} color={sys.database?.status === "ok" ? "success" : "warning"} />
          <Chip label={`API: ${sys.api?.status || "unknown"}`} color="success" />
          <Chip label={`Frontend: ${sys.frontend?.status || "unknown"}`} color="success" />
          <Typography variant="caption" color="text.secondary" sx={{ alignSelf: "center" }}>
            Checked {sys.checked_at?.slice(0, 19) || "—"}
          </Typography>
        </Stack>
      </PlatformQueryGuard>
    </Box>
  );
}
