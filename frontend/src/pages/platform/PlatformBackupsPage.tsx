import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Box, Button, Chip, Stack, Typography } from "@mui/material";
import DataTable from "@/components/DataTable";
import StatCard from "@/components/platform/StatCard";
import PlatformQueryGuard from "@/components/platform/PlatformQueryGuard";
import { createBackup, fetchBackups } from "@/services/platformApi";

function fmtBytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

export default function PlatformBackupsPage() {
  const qc = useQueryClient();
  const { data, isLoading, isError, error } = useQuery({ queryKey: ["platform", "backups"], queryFn: fetchBackups });
  const createMut = useMutation({
    mutationFn: createBackup,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform", "backups"] }),
  });

  const payload = (data || {}) as {
    status?: { last_backup?: { name: string; size_bytes: number; modified_at: string }; status: string; backup_count: number };
    metadata?: Record<string, unknown>[];
  };
  const status = payload?.status;
  const meta = payload?.metadata || [];

  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Typography variant="h5" fontWeight={600}>Backup & Recovery</Typography>
        <Button variant="contained" onClick={() => createMut.mutate()} disabled={createMut.isPending}>
          Create Backup
        </Button>
      </Stack>

      <PlatformQueryGuard isLoading={isLoading} isError={isError} error={error as Error}>
        <>
          <Stack direction="row" spacing={2} sx={{ mb: 3 }} flexWrap="wrap">
            <StatCard label="Backup count" value={status?.backup_count ?? 0} />
            <StatCard
              label="Last backup"
              value={status?.last_backup?.modified_at?.slice(0, 16) || "None"}
            />
            <StatCard
              label="Last size"
              value={status?.last_backup ? fmtBytes(status.last_backup.size_bytes) : "—"}
            />
            <Box sx={{ display: "flex", alignItems: "center" }}>
              <Chip label={status?.status || "unknown"} color={status?.status === "ok" ? "success" : "default"} />
            </Box>
          </Stack>

          <Typography variant="subtitle1" fontWeight={600} sx={{ mb: 1 }}>Backup metadata</Typography>
          <DataTable
            columns={[
              { id: "created_at", label: "Created" },
              { id: "status", label: "Status" },
              { id: "dump_file", label: "Dump file" },
              { id: "database_url", label: "DB type" },
            ]}
            rows={meta}
            groupBy={{
              getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
            }}
          />
        </>
      </PlatformQueryGuard>
    </Box>
  );
}
