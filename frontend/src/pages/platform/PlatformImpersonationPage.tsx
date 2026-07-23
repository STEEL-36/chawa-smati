import { useQuery } from "@tanstack/react-query";
import { Box, Chip, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import { fetchImpersonationSessions } from "@/services/platformApi";

export default function PlatformImpersonationPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["platform", "impersonation"],
    queryFn: () => fetchImpersonationSessions(100),
  });

  const sessions = (data as Record<string, unknown>[]) || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 1 }}>Impersonation Audit</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Read-only, time-limited tenant access with full session logging.
      </Typography>

      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "platform_user", label: "Platform user" },
            { id: "tenant", label: "Tenant" },
            {
              id: "read_only", label: "Mode",
              render: (r) => (
                <Chip size="small" label={(r as { read_only?: boolean }).read_only ? "Read-only" : "Full"} color="info" />
              ),
            },
            { id: "started_at", label: "Start" },
            { id: "ended_at", label: "End" },
            { id: "ip_address", label: "IP" },
          ]}
          rows={sessions}
        />
      )}
    </Box>
  );
}
