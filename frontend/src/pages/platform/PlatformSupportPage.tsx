import { useQuery } from "@tanstack/react-query";
import { Box, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import { fetchPlatformSupport } from "@/services/platformApi";

export default function PlatformSupportPage() {
  const { data, isLoading } = useQuery({ queryKey: ["platform", "support"], queryFn: fetchPlatformSupport });
  const failed = (data as { failed_logins?: Record<string, unknown>[] })?.failed_logins || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Support</Typography>
      <Typography variant="subtitle2" sx={{ mb: 1 }}>Recent failed logins</Typography>
      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "action", label: "Action" },
            { id: "details", label: "Details" },
            { id: "created_at", label: "When" },
          ]}
          rows={failed}
        />
      )}
    </Box>
  );
}
