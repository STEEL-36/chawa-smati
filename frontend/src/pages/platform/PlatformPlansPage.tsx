import { useQuery } from "@tanstack/react-query";
import { Box, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import { fetchPlatformPlans } from "@/services/platformApi";

export default function PlatformPlansPage() {
  const { data, isLoading } = useQuery({ queryKey: ["platform", "plans"], queryFn: fetchPlatformPlans });
  const plans = (data as Record<string, unknown>[]) || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Plans</Typography>
      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "name", label: "Plan" },
            { id: "code", label: "Code" },
            { id: "max_users", label: "Max users" },
            { id: "max_storage_mb", label: "Storage (MB)" },
            { id: "price_monthly", label: "Price/mo" },
          ]}
          rows={plans}
        />
      )}
    </Box>
  );
}
