import { useState } from "react";
import {
  Alert, Box, Button, Checkbox, FormControlLabel, MenuItem, Stack, TextField, Typography, Chip,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import {
  createJobCard, deleteJobCard, fetchJobCards, fetchWorkflowBoard, JobCard, updateJobCard,
} from "@/services/jobCards";
import { fetchServicesFlags } from "@/services/settings";
import { useWorkspacePack } from "@/hooks/useWorkspacePack";
import { apiErrorMessage, formatDate } from "@/utils/format";

const STATUSES = ["draft", "scheduled", "in_progress", "completed", "cancelled"];

export default function ServicesPage() {
  const qc = useQueryClient();
  const { terminology, term, process } = useWorkspacePack();
  const jobLabel = term("job_card", "Job Card");
  const jobsLabel = terminology.job_card_plural || `${jobLabel}s`;
  const customerLabel = term("customer", "Customer");
  const processEnabled = Boolean(process?.enabled && process?.entity === "job_card");
  const processStages = process?.stages || [];
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [form, setForm] = useState({
    title: "",
    customer_name: "",
    notes: "",
    status: "draft",
  });

  const flagsQ = useQuery({
    queryKey: ["settings", "services"],
    queryFn: fetchServicesFlags,
  });
  const enabled = Boolean(flagsQ.data?.job_cards);

  const listQ = useQuery({
    queryKey: ["services", "job-cards"],
    queryFn: () => fetchJobCards(),
    enabled,
  });

  const boardQ = useQuery({
    queryKey: ["services", "workflow-board"],
    queryFn: fetchWorkflowBoard,
    enabled: enabled && processEnabled,
  });

  const createMut = useMutation({
    mutationFn: () => createJobCard({
      title: form.title.trim(),
      customer_name: form.customer_name.trim(),
      notes: form.notes.trim(),
      status: form.status,
      lines: [],
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["services", "job-cards"] });
      qc.invalidateQueries({ queryKey: ["services", "workflow-board"] });
      setForm({ title: "", customer_name: "", notes: "", status: "draft" });
      setOk(`${jobLabel} created.`);
      setError("");
    },
    onError: (e) => { setOk(""); setError(apiErrorMessage(e)); },
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) => updateJobCard(id, { status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["services", "job-cards"] });
      setOk("Status updated.");
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const stageMut = useMutation({
    mutationFn: ({ id, workflow_stage }: { id: number; workflow_stage: string }) =>
      updateJobCard(id, { workflow_stage }),
    onSuccess: (card) => {
      qc.invalidateQueries({ queryKey: ["services", "job-cards"] });
      qc.invalidateQueries({ queryKey: ["services", "workflow-board"] });
      const inv = card.workflow?.invoice_id;
      setOk(inv ? `Advanced — draft invoice #${inv} created.` : "Workflow stage updated.");
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const checklistMut = useMutation({
    mutationFn: ({ id, checklist }: { id: number; checklist: Record<string, boolean> }) =>
      updateJobCard(id, { checklist }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["services", "job-cards"] });
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const deleteMut = useMutation({
    mutationFn: deleteJobCard,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["services", "job-cards"] });
      qc.invalidateQueries({ queryKey: ["services", "workflow-board"] });
      setOk(`${jobLabel} deleted.`);
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const stageLabel = (id: string) =>
    processStages.find((s) => s.id === id)?.label || id.replace(/_/g, " ");

  if (flagsQ.isLoading) {
    return <Typography color="text.secondary">Loading…</Typography>;
  }

  if (!enabled) {
    return (
      <Box>
        <PageHeader title="Services" subtitle={jobsLabel} />
        <Alert severity="info">
          {jobsLabel} are disabled for this workspace. An admin can enable{" "}
          <strong>services.job_cards</strong> under Admin Portal → Service Features.
        </Alert>
      </Box>
    );
  }

  const board = boardQ.data;

  return (
    <Box>
      <PageHeader
        title="Services"
        subtitle={
          processEnabled && process?.label
            ? `${jobsLabel} — ${process.label}`
            : jobsLabel
        }
      />
      {error && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError("")}>{error}</Alert>}
      {ok && <Alert severity="success" sx={{ mb: 2 }} onClose={() => setOk("")}>{ok}</Alert>}

      {processEnabled && processStages.length > 0 && (
        <Alert severity="info" sx={{ mb: 2 }}>
          <Typography variant="caption" fontWeight={600} display="block" sx={{ mb: 0.5 }}>
            Business process
          </Typography>
          <Typography variant="caption">
            {processStages.map((s) => s.label).join(" → ")}
          </Typography>
        </Alert>
      )}

      {board?.enabled && (
        <Stack direction="row" spacing={1} flexWrap="wrap" sx={{ mb: 2 }}>
          {(board.stages || []).map((s) => (
            <Chip
              key={s.id}
              size="small"
              label={`${s.label}: ${board.counts?.[s.id] ?? 0}`}
              variant="outlined"
            />
          ))}
          <Chip size="small" color="primary" label={`Open: ${board.open_jobs ?? 0}`} />
        </Stack>
      )}

      <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 3 }}>
        <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 1 }}>New {jobLabel.toLowerCase()}</Typography>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2} flexWrap="wrap">
          <TextField
            label="Title"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            sx={{ minWidth: 200, flex: 1 }}
            required
          />
          <TextField
            label={customerLabel}
            value={form.customer_name}
            onChange={(e) => setForm({ ...form, customer_name: e.target.value })}
            sx={{ minWidth: 160, flex: 1 }}
          />
          {!processEnabled && (
            <TextField
              select
              label="Status"
              value={form.status}
              onChange={(e) => setForm({ ...form, status: e.target.value })}
              sx={{ width: 160 }}
            >
              {STATUSES.map((s) => (
                <MenuItem key={s} value={s}>{s.replace(/_/g, " ")}</MenuItem>
              ))}
            </TextField>
          )}
          <TextField
            label="Notes"
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
            sx={{ minWidth: 200, flex: 1 }}
          />
          <Button
            variant="contained"
            disabled={!form.title.trim() || createMut.isPending}
            onClick={() => createMut.mutate()}
          >
            Create
          </Button>
        </Stack>
      </Box>

      <DataTable<JobCard>
        rows={listQ.data ?? []}
        loading={listQ.isLoading}
        columns={[
          { id: "id", label: "#", render: (r) => String(r.id) },
          { id: "title", label: "Title", render: (r) => r.title },
          { id: "customer", label: customerLabel, render: (r) => r.customer_name || "—" },
          {
            id: "stage",
            label: processEnabled ? "Stage" : "Status",
            render: (r) => (
              <Chip
                size="small"
                label={
                  processEnabled && r.workflow?.stage
                    ? stageLabel(r.workflow.stage)
                    : String(r.status).replace(/_/g, " ")
                }
              />
            ),
          },
          {
            id: "created",
            label: "Created",
            render: (r) => (r.created_at ? formatDate(r.created_at) : "—"),
          },
          {
            id: "actions",
            label: "Actions",
            render: (r) => (
              <Stack spacing={1} sx={{ py: 0.5, minWidth: 220 }}>
                {processEnabled ? (
                  <>
                    {(r.workflow?.checklist_template || []).length > 0 && (
                      <Stack>
                        {(r.workflow?.checklist_template || []).map((item) => (
                          <FormControlLabel
                            key={item.id}
                            sx={{ m: 0 }}
                            control={
                              <Checkbox
                                size="small"
                                checked={Boolean(r.workflow?.checklist?.[item.id])}
                                onChange={(e) =>
                                  checklistMut.mutate({
                                    id: r.id,
                                    checklist: {
                                      ...(r.workflow?.checklist || {}),
                                      [item.id]: e.target.checked,
                                    },
                                  })
                                }
                              />
                            }
                            label={
                              <Typography variant="caption">
                                {item.label}{item.required ? " *" : ""}
                              </Typography>
                            }
                          />
                        ))}
                      </Stack>
                    )}
                    <TextField
                      select
                      size="small"
                      label="Advance to"
                      value=""
                      SelectProps={{ displayEmpty: true }}
                      onChange={(e) => {
                        const v = e.target.value;
                        if (v) stageMut.mutate({ id: r.id, workflow_stage: v });
                      }}
                      sx={{ minWidth: 160 }}
                    >
                      <MenuItem value="" disabled>
                        {(r.workflow?.allowed_next || []).length
                          ? "Next stage…"
                          : "Complete"}
                      </MenuItem>
                      {(r.workflow?.allowed_next || []).map((sid) => (
                        <MenuItem key={sid} value={sid}>{stageLabel(sid)}</MenuItem>
                      ))}
                    </TextField>
                  </>
                ) : (
                  <TextField
                    select
                    size="small"
                    value={r.status}
                    onChange={(e) => statusMut.mutate({ id: r.id, status: e.target.value })}
                    sx={{ minWidth: 140 }}
                  >
                    {STATUSES.map((s) => (
                      <MenuItem key={s} value={s}>{s.replace(/_/g, " ")}</MenuItem>
                    ))}
                  </TextField>
                )}
                <Button size="small" color="error" onClick={() => deleteMut.mutate(r.id)}>
                  Delete
                </Button>
              </Stack>
            ),
          },
        ]}
      />
    </Box>
  );
}
