import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Box, Button, Chip, Stack, TextField, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import {
  deactivatePlatformUser, enablePlatformUser, fetchPlatformUsers, fetchUserLoginHistory,
  forceLogoutPlatformUser, resetPlatformUserPassword,
} from "@/services/platformApi";

export default function PlatformUsersPage() {
  const [q, setQ] = useState("");
  const [tenantId, setTenantId] = useState("");
  const [resetId, setResetId] = useState<number | null>(null);
  const [historyId, setHistoryId] = useState<number | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const qc = useQueryClient();

  const params: Record<string, string | number | boolean> = { q };
  if (tenantId) params.tenant_id = Number(tenantId);

  const { data, isLoading } = useQuery({
    queryKey: ["platform", "users", q, tenantId],
    queryFn: () => fetchPlatformUsers(params),
  });
  const historyQ = useQuery({
    queryKey: ["platform", "user-history", historyId],
    queryFn: () => fetchUserLoginHistory(historyId!),
    enabled: !!historyId,
  });

  const resetMut = useMutation({
    mutationFn: () => resetPlatformUserPassword(resetId!, newPassword),
    onSuccess: () => { setResetId(null); setNewPassword(""); qc.invalidateQueries({ queryKey: ["platform", "users"] }); },
  });

  const items = (data as { items?: Record<string, unknown>[] })?.items || [];
  const history = (historyQ.data as Record<string, unknown>[]) || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>User Management</Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} sx={{ mb: 2 }}>
        <TextField label="Search name/email" value={q} onChange={(e) => setQ(e.target.value)} size="small" />
        <TextField label="Tenant ID filter" value={tenantId} onChange={(e) => setTenantId(e.target.value)} size="small" />
      </Stack>

      {resetId && (
        <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
          <TextField label="New password" type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} size="small" />
          <Button variant="contained" onClick={() => resetMut.mutate()}>Reset</Button>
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
            { id: "status", label: "Status", render: (r) => <Chip size="small" label={(r as { is_active?: boolean }).is_active ? "active" : "disabled"} color={(r as { is_active?: boolean }).is_active ? "success" : "default"} /> },
            {
              id: "actions", label: "Actions",
              render: (r) => {
                const id = (r as { id: number }).id;
                const active = (r as { is_active?: boolean }).is_active;
                return (
                  <Stack direction="row" spacing={0.5} flexWrap="wrap">
                    <Button size="small" onClick={() => setResetId(id)}>Reset pwd</Button>
                    <Button size="small" onClick={() => setHistoryId(id)}>History</Button>
                    {active ? (
                      <>
                        <Button size="small" color="warning" onClick={() => deactivatePlatformUser(id).then(() => qc.invalidateQueries({ queryKey: ["platform", "users"] }))}>Disable</Button>
                        <Button size="small" onClick={() => forceLogoutPlatformUser(id)}>Force logout</Button>
                      </>
                    ) : (
                      <Button size="small" onClick={() => enablePlatformUser(id).then(() => qc.invalidateQueries({ queryKey: ["platform", "users"] }))}>Enable</Button>
                    )}
                  </Stack>
                );
              },
            },
          ]}
          rows={items}
          groupBy={{
            getKey: (r) => String((r as { role?: string }).role ?? "").toLowerCase() || "unknown",
          }}
        />
      )}

      {historyId && (
        <Box sx={{ mt: 3 }}>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>Login history (user #{historyId})</Typography>
          <DataTable columns={[
            { id: "action", label: "Action" },
            { id: "ip_address", label: "IP" },
            { id: "created_at", label: "When" },
          ]} rows={history} />
        </Box>
      )}
    </Box>
  );
}
