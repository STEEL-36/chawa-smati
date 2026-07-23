import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Box, Stack, Tab, Tabs, TextField, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import { fetchPlatformSupport, fetchSupportAuditLogs } from "@/services/platformApi";

export default function PlatformSupportPage() {
  const [tab, setTab] = useState(0);
  const [tenantFilter, setTenantFilter] = useState("");

  const { data, isLoading } = useQuery({ queryKey: ["platform", "support"], queryFn: fetchPlatformSupport });
  const auditQ = useQuery({ queryKey: ["platform", "support-audit"], queryFn: () => fetchSupportAuditLogs(200) });

  const failed = (data as { failed_logins?: Record<string, unknown>[] })?.failed_logins || [];
  const audit = (auditQ.data as Record<string, unknown>[]) || [];
  const filteredAudit = tenantFilter
    ? audit.filter((r) => String((r as { organization_id?: number }).organization_id) === tenantFilter)
    : audit;

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Support Center</Typography>
      <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 2 }}>
        <Tab label="Failed logins" />
        <Tab label="Activity logs" />
      </Tabs>

      {tab === 0 && (
        isLoading ? <Typography>Loading…</Typography> : (
          <DataTable
            columns={[
              { id: "action", label: "Action" },
              { id: "details", label: "Details" },
              { id: "created_at", label: "When" },
            ]}
            rows={failed}
            groupBy={{
              getKey: (r) => String((r as { action?: string }).action ?? "").toLowerCase() || "other",
            }}
          />
        )
      )}

      {tab === 1 && (
        <>
          <Stack direction="row" spacing={2} sx={{ mb: 2 }}>
            <TextField label="Filter by tenant ID" size="small" value={tenantFilter} onChange={(e) => setTenantFilter(e.target.value)} />
          </Stack>
          <DataTable
            columns={[
              { id: "organization_id", label: "Tenant" },
              { id: "user_id", label: "User" },
              { id: "action", label: "Action" },
              { id: "details", label: "Details" },
              { id: "created_at", label: "When" },
            ]}
            rows={filteredAudit}
            groupBy={{
              getKey: (r) => String((r as { action?: string }).action ?? "").toLowerCase() || "other",
            }}
          />
        </>
      )}
    </Box>
  );
}
