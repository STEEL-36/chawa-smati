import { useQuery } from "@tanstack/react-query";
import { Box, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import { fetchPlatformAudit } from "@/services/platformApi";

export default function PlatformAuditPage() {
  const { data, isLoading } = useQuery({ queryKey: ["platform", "audit"], queryFn: () => fetchPlatformAudit(200) });
  const logs = (data as Record<string, unknown>[]) || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Platform Audit Log</Typography>
      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "action", label: "Action" },
            { id: "resource_type", label: "Resource" },
            { id: "resource_id", label: "ID" },
            { id: "details", label: "Details" },
            { id: "created_at", label: "When" },
          ]}
          rows={logs}
        />
      )}
    </Box>
  );
}
