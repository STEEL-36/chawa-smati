import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { Box, Button, MenuItem, Stack, TextField, Typography } from "@mui/material";
import {
  fetchPlatformPlans, fetchPlatformTenant, impersonateTenant, updateTenantPlan, updateTenantStatus,
} from "@/services/platformApi";

export default function PlatformTenantDetailPage() {
  const { id } = useParams();
  const tenantId = Number(id);
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["platform", "tenant", tenantId],
    queryFn: () => fetchPlatformTenant(tenantId),
    enabled: !!tenantId,
  });
  const plansQ = useQuery({ queryKey: ["platform", "plans"], queryFn: fetchPlatformPlans });

  const statusMut = useMutation({
    mutationFn: (s: string) => updateTenantStatus(tenantId, s),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform", "tenant", tenantId] }),
  });
  const planMut = useMutation({
    mutationFn: (plan_id: number) => updateTenantPlan(tenantId, plan_id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform", "tenant", tenantId] }),
  });
  const impMut = useMutation({
    mutationFn: () => impersonateTenant(tenantId),
    onSuccess: (res) => {
      const token = (res as { access_token?: string }).access_token;
      if (token) {
        window.open(`/app/dashboard?impersonation_token=${encodeURIComponent(token)}`, "_blank");
      }
    },
  });

  const t = data as Record<string, unknown> | undefined;
  const plans = (plansQ.data as Record<string, unknown>[]) || [];

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>{String(t?.name || "Tenant")}</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Status: {String(t?.status)} · Users: {String((t?.usage as { user_count?: number })?.user_count ?? 0)}
      </Typography>
      <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
        <Button variant="contained" onClick={() => statusMut.mutate("active")}>Activate</Button>
        <Button color="warning" onClick={() => statusMut.mutate("suspended")}>Suspend</Button>
        <Button color="error" onClick={() => statusMut.mutate("expired")}>Expire</Button>
        <Button onClick={() => impMut.mutate()}>View read-only</Button>
      </Stack>
      <TextField
        select label="Change plan" size="small" sx={{ minWidth: 200 }}
        onChange={(e) => planMut.mutate(Number(e.target.value))}
        defaultValue=""
      >
        <MenuItem value="">Select plan</MenuItem>
        {plans.map((p) => (
          <MenuItem key={String((p as { id: number }).id)} value={(p as { id: number }).id}>
            {String((p as { name?: string }).name)}
          </MenuItem>
        ))}
      </TextField>
    </Box>
  );
}
