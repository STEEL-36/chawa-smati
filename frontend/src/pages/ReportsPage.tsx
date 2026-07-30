import { useState, Fragment } from "react";
import {
  Button, MenuItem, Stack, TextField, Typography, TableContainer, Table,
  TableHead, TableRow, TableCell, TableBody, Paper, TablePagination,
  CircularProgress, Box
} from "@mui/material";
import KeyboardArrowDownIcon from "@mui/icons-material/KeyboardArrowDown";
import KeyboardArrowUpIcon from "@mui/icons-material/KeyboardArrowUp";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import { KpiGrid } from "@/components/KpiCard";
import {
  deleteBusinessPreset,
  exportBusinessReport,
  fetchBusinessPresets,
  fetchBusinessPreview,
  saveBusinessPreset,
} from "@/services/reports";
import { useWorkspacePack } from "@/hooks/useWorkspacePack";

const RANGES = [
  { id: "today", label: "Today" },
  { id: "7d", label: "Last 7d" },
  { id: "30d", label: "Last 30d" },
  { id: "all", label: "All" },
];

const FORMATS = [
  { id: "excel", label: "Excel" },
  { id: "word", label: "Word" },
  { id: "powerpoint", label: "PowerPoint" },
  { id: "csv", label: "CSV" },
  { id: "json", label: "JSON" },
];

type ReportsPageProps = {
  /** When true, omit page chrome (Manager embeds full Flet show_reports panel). */
  embedded?: boolean;
};

/** Mirrors Flet Settings show_reports / Manager-embedded business report builder. */
export default function ReportsPage({ embedded = false }: ReportsPageProps) {
  const qc = useQueryClient();
  const { reports: reportsPack, inventoryMode, terminology } = useWorkspacePack();
  const defaultFocus = String(reportsPack.default_focus || "inventory");
  const [module, setModule] = useState(
    defaultFocus === "revenue" || inventoryMode === "none" ? "finance" : "all",
  );
  const [range, setRange] = useState("30d");
  const [dept, setDept] = useState("all");
  const [format, setFormat] = useState("excel");
  const [page, setPage] = useState(1);
  const [presetName, setPresetName] = useState("");
  const [presetId, setPresetId] = useState("");
  const [collapsedSections, setCollapsedSections] = useState<Record<string, boolean>>({
    activity: false,
    transfer: false,
    audit: false,
  });

  const toggleSection = (secId: string) => {
    setCollapsedSections((prev) => ({ ...prev, [secId]: !prev[secId] }));
  };

  const previewQ = useQuery({
    queryKey: ["reports", "business", module, range, dept, page],
    queryFn: () => fetchBusinessPreview({ module, range, dept, page, page_size: 25 }),
  });
  const presetsQ = useQuery({ queryKey: ["reports", "business-presets"], queryFn: fetchBusinessPresets });

  const exportMut = useMutation({
    mutationFn: () => exportBusinessReport({
      module,
      range,
      dept: previewQ.data?.is_admin ? dept : previewQ.data?.dept,
      format,
      persist: true,
    }),
  });

  const savePresetMut = useMutation({
    mutationFn: () => saveBusinessPreset({
      name: presetName,
      module,
      range,
      format,
      dept: previewQ.data?.is_admin ? dept : (previewQ.data?.dept || "all"),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["reports", "business-presets"] });
      setPresetName("");
    },
  });

  const delPresetMut = useMutation({
    mutationFn: (id: string) => deleteBusinessPreset(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports", "business-presets"] }),
  });

  const p = previewQ.data;
  const headers = p?.headers ?? [];
  const pageRows = (p?.page_rows ?? []).slice(1);
  const pending = p?.pending;
  const stats = p?.stats as { activity?: number; transfers?: number; audits?: number; rows?: number } | undefined;

  return (
    <div>
      {!embedded && (
        <PageHeader
          title="Business Reports"
          subtitle={
            inventoryMode === "none" || defaultFocus === "revenue"
              ? `Revenue, ${terminology.customer_plural?.toLowerCase() || "customers"}, and finance — adapted for this workspace.`
              : inventoryMode === "internal"
                ? "Service delivery, consumables, revenue, and finance."
                : "Executive, operations, finance, inventory, HR, and document register — Flet Settings report builder."
          }
        />
      )}

      {pending && (
        <KpiGrid items={[
          { label: "Pending discounts", value: String(pending.discounts ?? 0) },
          { label: "Pending transfers", value: String(pending.transfers ?? 0) },
          { label: "Pending claims", value: String(pending.claims ?? 0) },
          { label: "Pending leaves", value: String(pending.leaves ?? 0) },
        ]} />
      )}

      <Typography variant="subtitle2" sx={{ mb: 1 }}>Report module</Typography>
      <Stack direction="row" spacing={1} sx={{ mb: 2, flexWrap: "wrap" }}>
        {(p?.modules ?? [
          { id: "all", label: "Executive Summary" },
          { id: "operations", label: "Sales & Expense Activity" },
          { id: "finance", label: "Finance & Billing" },
          { id: "inventory", label: "Inventory Control" },
          { id: "hr", label: "HR & Approvals" },
          { id: "documents", label: "Document Register" },
        ]).map((m) => (
          <Button
            key={m.id}
            size="small"
            variant={module === m.id ? "contained" : "outlined"}
            onClick={() => { setModule(m.id); setPage(1); }}
          >
            {m.label}
          </Button>
        ))}
      </Stack>

      <Stack direction="row" spacing={2} sx={{ mb: 2, flexWrap: "wrap" }} alignItems="center">
        <TextField select size="small" label="Range" value={range} onChange={(e) => { setRange(e.target.value); setPage(1); }} sx={{ minWidth: 140 }}>
          {RANGES.map((r) => <MenuItem key={r.id} value={r.id}>{r.label}</MenuItem>)}
        </TextField>
        <TextField
          select
          size="small"
          label="Department scope"
          value={p?.is_admin === false ? (p?.dept || dept) : dept}
          onChange={(e) => { setDept(e.target.value); setPage(1); }}
          disabled={p?.is_admin === false}
          sx={{ minWidth: 200 }}
        >
          {(p?.dept_options ?? [{ id: "all", name: "All Departments" }]).map((d) => (
            <MenuItem key={d.id} value={d.id}>{d.name}</MenuItem>
          ))}
        </TextField>
        <TextField select size="small" label="Format" value={format} onChange={(e) => setFormat(e.target.value)} sx={{ minWidth: 140 }}>
          {FORMATS.map((f) => <MenuItem key={f.id} value={f.id}>{f.label}</MenuItem>)}
        </TextField>
        <Button variant="contained" onClick={() => exportMut.mutate()} disabled={exportMut.isPending}>
          Generate / Export
        </Button>
        <Button
          variant="outlined"
          disabled={exportMut.isPending}
          onClick={async () => {
            try {
              await exportBusinessReport({ module, range, dept: previewQ.data?.is_admin ? dept : previewQ.data?.dept, format: "word", persist: false });
              await exportBusinessReport({ module, range, dept: previewQ.data?.is_admin ? dept : previewQ.data?.dept, format: "excel", persist: false });
              await exportBusinessReport({ module, range, dept: previewQ.data?.is_admin ? dept : previewQ.data?.dept, format: "powerpoint", persist: false });
            } catch {
              /* surface via exportMut if needed */
            }
          }}
        >
          Smoke test (Word/Excel/PPT)
        </Button>
        <Button
          variant="outlined"
          onClick={() => {
            const headers = p?.headers ?? [];
            const rows = (p?.page_rows ?? []).slice(1);
            const html = `<!doctype html><html><head><title>${p?.module_label ?? "Report"}</title>
<style>body{font-family:sans-serif;padding:16px}table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:4px 8px;font-size:12px}th{background:#eee}</style>
</head><body><h2>${p?.module_label ?? "Business Report"}</h2>
<p>${p?.dept_label ?? ""} · ${p?.stats?.rows ?? 0} rows</p>
<table><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
<tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${String(c ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table>
<script>window.print()</script></body></html>`;
            const w = window.open("", "_blank");
            if (w) { w.document.write(html); w.document.close(); }
          }}
        >
          Print
        </Button>
      </Stack>

      <Stack direction="row" spacing={2} sx={{ mb: 2, flexWrap: "wrap" }} alignItems="center">
        <TextField size="small" label="Preset name" value={presetName} onChange={(e) => setPresetName(e.target.value)} />
        <Button variant="outlined" disabled={!presetName.trim() || savePresetMut.isPending} onClick={() => savePresetMut.mutate()}>
          Save preset
        </Button>
        <TextField select size="small" label="Saved presets" value={presetId} onChange={(e) => setPresetId(e.target.value)} sx={{ minWidth: 180 }}>
          <MenuItem value="">Select…</MenuItem>
          {(presetsQ.data ?? []).map((pr) => (
            <MenuItem key={pr.id} value={pr.id}>{pr.name}</MenuItem>
          ))}
        </TextField>
        <Button
          variant="outlined"
          disabled={!presetId}
          onClick={() => {
            const pr = (presetsQ.data ?? []).find((x) => x.id === presetId);
            if (!pr) return;
            setModule(pr.module);
            setRange(pr.range);
            setFormat(pr.format);
            setDept(pr.dept);
            setPage(1);
          }}
        >
          Apply preset
        </Button>
        <Button variant="outlined" color="error" disabled={!presetId} onClick={() => delPresetMut.mutate(presetId)}>
          Delete preset
        </Button>
      </Stack>

      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
        {p?.module_label ?? "Report"} · {p?.dept_label ?? ""} · {String(stats?.rows ?? 0)} rows
        {" · "}activity {String(stats?.activity ?? 0)}
        {" / "}transfers {String(stats?.transfers ?? 0)}
        {" / "}audits {String(stats?.audits ?? 0)}
      </Typography>

      {previewQ.isLoading ? (
        <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
          <CircularProgress />
        </Box>
      ) : (p?.total ?? 0) === 0 ? (
        <Paper variant="outlined" sx={{ p: 4, textAlign: "center", color: "text.secondary" }}>
          No records in selected report scope.
        </Paper>
      ) : (
        <Paper variant="outlined">
          <TableContainer>
            <Table size="small">
              <TableHead>
                <TableRow>
                  {headers.map((h) => (
                    <TableCell key={h} sx={{ fontWeight: 700, textTransform: "capitalize", fontSize: 12 }}>
                      {h.replace(/_/g, " ")}
                    </TableCell>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                {[
                  { id: "activity", label: "Activity Logs", count: stats?.activity ?? 0 },
                  { id: "transfer", label: "Inventory Transfers", count: stats?.transfers ?? 0 },
                  { id: "audit", label: "Approval Audits", count: stats?.audits ?? 0 },
                ]
                  .filter((sec) => sec.count > 0 || pageRows.slice(1).some((r) => r[8] === sec.id))
                  .map((sec) => {
                    const mappedRows = pageRows.slice(1).map((row, idx) => {
                      const obj: Record<string, unknown> = { id: idx };
                      headers.forEach((h, i) => {
                        obj[h] = row[i];
                      });
                      return obj;
                    });
                    const secRows = mappedRows.filter((r) => r.section === sec.id);
                    const isCollapsed = collapsedSections[sec.id];
                    const Icon = isCollapsed ? KeyboardArrowDownIcon : KeyboardArrowUpIcon;

                    return (
                      <Fragment key={`group-${sec.id}`}>
                        <TableRow
                          onClick={() => toggleSection(sec.id)}
                          sx={{
                            bgcolor: "action.hover",
                            cursor: "pointer",
                            "&:hover": { bgcolor: "action.selected" },
                            userSelect: "none",
                          }}
                        >
                          <TableCell colSpan={headers.length} sx={{ py: 1 }}>
                            <Stack direction="row" alignItems="center" spacing={1}>
                              <Icon fontSize="small" sx={{ color: "text.secondary" }} />
                              <Typography variant="subtitle2" fontWeight={700} sx={{ flex: 1, fontSize: 13 }}>
                                {sec.label} ({sec.count} total records)
                              </Typography>
                            </Stack>
                          </TableCell>
                        </TableRow>

                        {!isCollapsed &&
                          (secRows.length === 0 ? (
                            <TableRow key={`empty-${sec.id}`}>
                              <TableCell
                                colSpan={headers.length}
                                align="center"
                                sx={{ py: 2, color: "text.secondary", fontStyle: "italic", fontSize: 12 }}
                              >
                                No records of this type on this page.
                              </TableCell>
                            </TableRow>
                          ) : (
                            secRows.map((row, idx) => (
                              <TableRow key={`row-${sec.id}-${row.id ?? idx}`} hover>
                                {headers.map((h) => (
                                  <TableCell key={h} sx={{ fontSize: 12 }}>
                                    {String(row[h] ?? "")}
                                  </TableCell>
                                ))}
                              </TableRow>
                            ))
                          ))}
                      </Fragment>
                    );
                  })}
              </TableBody>
            </Table>
          </TableContainer>
          <TablePagination
            component="div"
            count={p?.total ?? 0}
            page={Math.max(0, page - 1)}
            onPageChange={(_, p0) => setPage(p0 + 1)}
            rowsPerPage={25}
            rowsPerPageOptions={[25]}
          />
        </Paper>
      )}
    </div>
  );
}
