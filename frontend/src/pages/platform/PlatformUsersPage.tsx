import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Box, Button, Stack, TextField, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import { fetchPlatformUsers, resetPlatformUserPassword } from "@/services/platformApi";

export default function PlatformUsersPage() {
  const [q, setQ] = useState("");
  const [resetId, setResetId] = useState<number | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["platform", "users", q],
    queryFn: () => fetchPlatformUsers({ q, admin_only: false }),
  });
  const resetMut = useMutation({
    mutationFn: () => resetPlatformUserPassword(resetId!, newPassword),
    onSuccess: () => { setResetId(null); setNewPassword(""); qc.invalidateQueries({ queryKey: ["platform", "users"] }); },
  });

  const items = (data as { items?: Record<string, unknown>[] })?.items || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>All Users</Typography>
      <TextField label="Search" value={q} onChange={(e) => setQ(e.target.value)} size="small" sx={{ mb: 2 }} />
      {resetId && (
        <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
          <TextField label="New password" type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} size="small" />
          <Button variant="contained" onClick={() => resetMut.mutate()}>Reset password</Button>
          <Button onClick={() => setResetId(null)}>Cancel</Button>
        </Stack>
      )}
      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "full_name", label: "Name" },
            { id: "email", label: "Email" },
            { id: "tenant_name", label: "Tenant" },
            { id: "role", label: "Role" },
            {
              id: "actions", label: "Actions",
              render: (r) => (
                <Button size="small" onClick={() => setResetId((r as { id: number }).id)}>Reset password</Button>
              ),
            },
          ]}
          rows={items}
        />
      )}
    </Box>
  );
}
