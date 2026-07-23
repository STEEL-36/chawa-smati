import { useQuery } from "@tanstack/react-query";
import { Box, Grid, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import StatCard from "@/components/platform/StatCard";
import PlatformQueryGuard from "@/components/platform/PlatformQueryGuard";
import { fetchPlatformSecurity } from "@/services/platformApi";

export default function PlatformSecurityPage() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["platform", "security"],
    queryFn: fetchPlatformSecurity,
  });

  const sec = (data || {}) as {
    failed_logins?: Record<string, unknown>[];
    blocked_accounts?: number;
    active_sessions?: number;
    expired_sessions?: number;
    mfa_enabled_operators?: number;
  };

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Security Center</Typography>
      <PlatformQueryGuard isLoading={isLoading} isError={isError} error={error as Error}>
        <Grid container spacing={2} sx={{ mb: 3 }}>
          <Grid item xs={6} md={3}><StatCard label="Blocked accounts" value={sec.blocked_accounts ?? 0} /></Grid>
          <Grid item xs={6} md={3}><StatCard label="Active sessions" value={sec.active_sessions ?? 0} /></Grid>
          <Grid item xs={6} md={3}><StatCard label="Expired sessions" value={sec.expired_sessions ?? 0} /></Grid>
          <Grid item xs={6} md={3}><StatCard label="MFA enabled (operators)" value={sec.mfa_enabled_operators ?? 0} /></Grid>
        </Grid>

        <Typography variant="subtitle1" fontWeight={600} sx={{ mb: 1 }}>Recent failed logins</Typography>
        <DataTable
          columns={[
            { id: "action", label: "Action" },
            { id: "organization_id", label: "Tenant" },
            { id: "details", label: "Details" },
            { id: "created_at", label: "When" },
          ]}
          rows={sec.failed_logins || []}
        />
      </PlatformQueryGuard>
    </Box>
  );
}
