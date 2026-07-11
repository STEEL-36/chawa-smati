import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Box, Button, Chip, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import DataTable from "@/components/DataTable";
import { fetchPlatformTenants, updateTenantStatus } from "@/services/platformApi";

export default function PlatformTenantsPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["platform", "tenants", q, status],
    queryFn: () => fetchPlatformTenants({ q, status }),
  });

  const statusMut = useMutation({
    mutationFn: ({ id, s }: { id: number; s: string }) => updateTenantStatus(id, s),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform", "tenants"] }),
  });

  const items = (data as { items?: Record<string, unknown>[] })?.items || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Tenants</Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} sx={{ mb: 2 }}>
        <TextField label="Search" value={q} onChange={(e) => setQ(e.target.value)} size="small" />
        <TextField select label="Status" value={status} onChange={(e) => setStatus(e.target.value)} size="small" sx={{ minWidth: 140 }}>
          <MenuItem value="">All</MenuItem>
          {["trial", "active", "suspended", "expired", "cancelled"].map((s) => (
            <MenuItem key={s} value={s}>{s}</MenuItem>
          ))}
        </TextField>
      </Stack>
      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "name", label: "Name" },
            { id: "slug", label: "Slug" },
            {
              id: "status", label: "Status",
              render: (r) => <Chip size="small" label={String((r as { status?: string }).status)} />,
            },
            {
              id: "plan", label: "Plan",
              render: (r) => String((r as { plan?: { name?: string } }).plan?.name || "—"),
            },
            {
              id: "actions", label: "Actions",
              render: (r) => {
                const id = (r as { id: number }).id;
                return (
                  <Stack direction="row" spacing={1}>
                    <Button size="small" onClick={() => navigate(`/platform/tenants/${id}`)}>View</Button>
                    <Button size="small" onClick={() => statusMut.mutate({ id, s: "active" })}>Activate</Button>
                    <Button size="small" color="warning" onClick={() => statusMut.mutate({ id, s: "suspended" })}>Suspend</Button>
                  </Stack>
                );
              },
            },
          ]}
          rows={items}
        />
      )}
    </Box>
  );
}
