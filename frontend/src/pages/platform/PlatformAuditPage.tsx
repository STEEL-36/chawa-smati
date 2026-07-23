import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Box, Button, Stack, TextField, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import { fetchPlatformAudit } from "@/services/platformApi";

function exportCsv(rows: Record<string, unknown>[]) {
  if (!rows.length) return;
  const keys = Object.keys(rows[0]);
  const lines = [keys.join(","), ...rows.map((r) => keys.map((k) => JSON.stringify(r[k] ?? "")).join(","))];
  const blob = new Blob([lines.join("\n")], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `platform-audit-${Date.now()}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export default function PlatformAuditPage() {
  const [action, setAction] = useState("");
  const [tenantId, setTenantId] = useState("");
  const [limit, setLimit] = useState(200);

  const { data, isLoading, refetch } = useQuery({
    queryKey: ["platform", "audit", action, tenantId, limit],
    queryFn: () => fetchPlatformAudit(limit, action, tenantId ? Number(tenantId) : undefined),
  });

  const logs = (data as Record<string, unknown>[]) || [];

  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Typography variant="h5" fontWeight={600}>Audit Center</Typography>
        <Button variant="outlined" onClick={() => exportCsv(logs)} disabled={!logs.length}>Export CSV</Button>
      </Stack>

      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} sx={{ mb: 2 }}>
        <TextField label="Action filter" size="small" value={action} onChange={(e) => setAction(e.target.value)} />
        <TextField label="Tenant ID" size="small" value={tenantId} onChange={(e) => setTenantId(e.target.value)} />
        <TextField type="number" label="Limit" size="small" value={limit} onChange={(e) => setLimit(Number(e.target.value))} />
        <Button variant="contained" onClick={() => refetch()}>Apply</Button>
      </Stack>

      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "action", label: "Action" },
            { id: "resource_type", label: "Resource" },
            { id: "resource_id", label: "ID" },
            { id: "details", label: "Details" },
            { id: "created_at", label: "When" },
          ]}
          rows={logs}
          groupBy={{
            getKey: (r) => String((r as { action?: string }).action ?? "").toLowerCase() || "other",
          }}
        />
      )}
    </Box>
  );
}
