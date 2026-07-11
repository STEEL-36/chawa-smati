import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Box, Button, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import { approvePayment, fetchPlatformBilling } from "@/services/platformApi";

export default function PlatformBillingPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["platform", "billing"], queryFn: fetchPlatformBilling });
  const approveMut = useMutation({
    mutationFn: (id: number) => approvePayment(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform", "billing"] }),
  });

  const payments = (data as { payments?: Record<string, unknown>[] })?.payments || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Billing</Typography>
      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "id", label: "ID" },
            { id: "organization_id", label: "Org" },
            { id: "amount", label: "Amount" },
            { id: "status", label: "Status" },
            {
              id: "actions", label: "Actions",
              render: (r) => {
                const id = (r as { id: number }).id;
                const st = (r as { status?: string }).status;
                return st === "pending" ? (
                  <Button size="small" onClick={() => approveMut.mutate(id)}>Approve</Button>
                ) : null;
              },
            },
          ]}
          rows={payments}
        />
      )}
    </Box>
  );
}
