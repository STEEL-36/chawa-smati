import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import DataTable from "@/components/DataTable";
import {
  createPlatformTenant, fetchPlatformTenants, updateTenantStatus,
} from "@/services/platformApi";

function fmtBytes(n?: number) {
  if (!n) return "—";
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 ** 2).toFixed(1)} MB`;
}

export default function PlatformTenantsPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    business_name: "", admin_name: "", admin_email: "", admin_password: "", plan_code: "starter",
  });

  const { data, isLoading } = useQuery({
    queryKey: ["platform", "tenants", q, status],
    queryFn: () => fetchPlatformTenants({ q, status }),
  });

  const statusMut = useMutation({
    mutationFn: ({ id, s }: { id: number; s: string }) => updateTenantStatus(id, s),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform", "tenants"] }),
  });

  const createMut = useMutation({
    mutationFn: () => createPlatformTenant(form),
    onSuccess: () => {
      setCreateOpen(false);
      qc.invalidateQueries({ queryKey: ["platform", "tenants"] });
    },
  });

  const items = (data as { items?: Record<string, unknown>[] })?.items || [];

  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Typography variant="h5" fontWeight={600}>Tenant Management</Typography>
        <Button variant="contained" onClick={() => setCreateOpen(true)}>Create Tenant</Button>
      </Stack>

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
            { id: "name", label: "Business Name" },
            { id: "plan", label: "Plan", render: (r) => String((r as { plan?: { name?: string } }).plan?.name || "—") },
            { id: "users", label: "Users", render: (r) => String((r as { usage?: { user_count?: number } }).usage?.user_count ?? 0) },
            { id: "storage", label: "Storage", render: (r) => fmtBytes((r as { usage?: { storage_bytes?: number } }).usage?.storage_bytes) },
            { id: "status", label: "Status", render: (r) => <Chip size="small" label={String((r as { status?: string }).status)} /> },
            { id: "locked", label: "Locked", render: (r) => (r as { is_locked?: boolean }).is_locked ? "Yes" : "No" },
            { id: "created", label: "Created", render: (r) => String((r as { created_at?: string }).created_at || "").slice(0, 10) },
            { id: "activity", label: "Last Activity", render: (r) => String((r as { usage?: { last_activity_at?: string } }).usage?.last_activity_at || "—").slice(0, 16) },
            {
              id: "actions", label: "Actions",
              render: (r) => {
                const id = (r as { id: number }).id;
                return (
                  <Stack direction="row" spacing={0.5} flexWrap="wrap">
                    <Button size="small" onClick={() => navigate(`/platform/tenants/${id}`)}>View</Button>
                    <Button size="small" onClick={() => statusMut.mutate({ id, s: "active" })}>Activate</Button>
                    <Button size="small" color="warning" onClick={() => statusMut.mutate({ id, s: "suspended" })}>Suspend</Button>
                  </Stack>
                );
              },
            },
          ]}
          rows={items}
          groupBy={{
            getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
          }}
        />
      )}

      <Dialog open={createOpen} onClose={() => setCreateOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Create Tenant</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField label="Business Name" value={form.business_name} onChange={(e) => setForm({ ...form, business_name: e.target.value })} fullWidth />
            <TextField label="Admin Name" value={form.admin_name} onChange={(e) => setForm({ ...form, admin_name: e.target.value })} fullWidth />
            <TextField label="Admin Email" type="email" value={form.admin_email} onChange={(e) => setForm({ ...form, admin_email: e.target.value })} fullWidth />
            <TextField label="Admin Password" type="password" value={form.admin_password} onChange={(e) => setForm({ ...form, admin_password: e.target.value })} fullWidth />
            <TextField select label="Plan" value={form.plan_code} onChange={(e) => setForm({ ...form, plan_code: e.target.value })} fullWidth>
              {["starter", "professional", "enterprise"].map((p) => <MenuItem key={p} value={p}>{p}</MenuItem>)}
            </TextField>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setCreateOpen(false)}>Cancel</Button>
          <Button variant="contained" onClick={() => createMut.mutate()} disabled={createMut.isPending}>Create</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
