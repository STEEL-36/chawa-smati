import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import {
  Box, Button, Card, CardContent, Chip, Divider, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import DataTable from "@/components/DataTable";
import {
  deleteTenant, fetchPlatformPlans, fetchPlatformTenant, fetchTenantAudit,
  impersonateTenant, lockTenant, resetTenantAdminPassword, updateTenantPlan, updateTenantStatus,
} from "@/services/platformApi";

export default function PlatformTenantDetailPage() {
  const { id } = useParams();
  const tenantId = Number(id);
  const qc = useQueryClient();
  const [adminPw, setAdminPw] = useState("");

  const { data } = useQuery({
    queryKey: ["platform", "tenant", tenantId],
    queryFn: () => fetchPlatformTenant(tenantId),
    enabled: !!tenantId,
  });
  const plansQ = useQuery({ queryKey: ["platform", "plans"], queryFn: fetchPlatformPlans });
  const auditQ = useQuery({
    queryKey: ["platform", "tenant-audit", tenantId],
    queryFn: () => fetchTenantAudit(tenantId),
    enabled: !!tenantId,
  });

  const inv = () => qc.invalidateQueries({ queryKey: ["platform", "tenant", tenantId] });
  const statusMut = useMutation({ mutationFn: (s: string) => updateTenantStatus(tenantId, s), onSuccess: inv });
  const planMut = useMutation({ mutationFn: (plan_id: number) => updateTenantPlan(tenantId, plan_id), onSuccess: inv });
  const lockMut = useMutation({ mutationFn: (locked: boolean) => lockTenant(tenantId, locked), onSuccess: inv });
  const delMut = useMutation({ mutationFn: () => deleteTenant(tenantId), onSuccess: inv });
  const pwMut = useMutation({
    mutationFn: () => resetTenantAdminPassword(tenantId, adminPw),
    onSuccess: () => { setAdminPw(""); inv(); },
  });
  const impMut = useMutation({
    mutationFn: () => impersonateTenant(tenantId),
    onSuccess: (res) => {
      const token = (res as { access_token?: string }).access_token;
      if (token) window.open(`/app/dashboard?impersonation_token=${encodeURIComponent(token)}`, "_blank");
    },
  });

  const t = data as Record<string, unknown> | undefined;
  const usage = (t?.usage as Record<string, unknown>) || {};
  const plans = (plansQ.data as Record<string, unknown>[]) || [];
  const audit = (auditQ.data as Record<string, unknown>[]) || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 1 }}>{String(t?.name || "Tenant")}</Typography>
      <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
        <Chip label={String(t?.status)} />
        {(t?.is_locked as boolean) && <Chip color="warning" label="Locked" />}
      </Stack>

      <GridCards t={t} usage={usage} />

      <Stack direction="row" spacing={1} flexWrap="wrap" sx={{ mb: 2, mt: 2 }}>
        <Button variant="contained" onClick={() => statusMut.mutate("active")}>Activate</Button>
        <Button color="warning" onClick={() => statusMut.mutate("suspended")}>Suspend</Button>
        <Button color="error" onClick={() => statusMut.mutate("expired")}>Expire</Button>
        <Button onClick={() => lockMut.mutate(true)}>Lock</Button>
        <Button onClick={() => lockMut.mutate(false)}>Unlock</Button>
        <Button color="error" variant="outlined" onClick={() => delMut.mutate()}>Delete (cancel)</Button>
        <Button onClick={() => impMut.mutate()}>View read-only</Button>
      </Stack>

      <TextField select label="Assign plan" size="small" sx={{ minWidth: 200, mb: 2 }}
        onChange={(e) => planMut.mutate(Number(e.target.value))} defaultValue="">
        <MenuItem value="">Select plan</MenuItem>
        {plans.map((p) => (
          <MenuItem key={String((p as { id: number }).id)} value={(p as { id: number }).id}>
            {String((p as { name?: string }).name)}
          </MenuItem>
        ))}
      </TextField>

      <Divider sx={{ my: 2 }} />
      <Typography variant="subtitle2" sx={{ mb: 1 }}>Reset tenant admin password</Typography>
      <Stack direction="row" spacing={1} sx={{ mb: 3 }}>
        <TextField size="small" type="password" label="New password" value={adminPw} onChange={(e) => setAdminPw(e.target.value)} />
        <Button variant="contained" onClick={() => pwMut.mutate()} disabled={!adminPw}>Reset</Button>
      </Stack>

      <Typography variant="subtitle2" sx={{ mb: 1 }}>Audit trail</Typography>
      <DataTable
        columns={[
          { id: "source", label: "Source" },
          { id: "action", label: "Action" },
          { id: "details", label: "Details" },
          { id: "created_at", label: "When" },
        ]}
        rows={audit}
        groupBy={{
          getKey: (r) => String((r as { action?: string }).action ?? "").toLowerCase() || "other",
        }}
      />
    </Box>
  );
}

function GridCards({ t, usage }: { t?: Record<string, unknown>; usage: Record<string, unknown> }) {
  return (
    <Stack direction={{ xs: "column", md: "row" }} spacing={2}>
      <Card sx={{ flex: 1 }}><CardContent>
        <Typography variant="caption" color="text.secondary">Subscription</Typography>
        <Typography>{String((t?.plan as { name?: string })?.name || "—")}</Typography>
        <Typography variant="body2">Status: {String(t?.subscription_status || t?.status)}</Typography>
      </CardContent></Card>
      <Card sx={{ flex: 1 }}><CardContent>
        <Typography variant="caption" color="text.secondary">Usage</Typography>
        <Typography>Users: {String(usage.user_count ?? 0)}</Typography>
        <Typography variant="body2">Storage: {String(usage.storage_bytes ?? 0)} bytes</Typography>
      </CardContent></Card>
      <Card sx={{ flex: 1 }}><CardContent>
        <Typography variant="caption" color="text.secondary">Billing</Typography>
        <Typography>{String((t?.billing as { billing_email?: string })?.billing_email || "—")}</Typography>
      </CardContent></Card>
    </Stack>
  );
}