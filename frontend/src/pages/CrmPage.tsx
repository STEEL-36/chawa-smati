import { useMemo, useState } from "react";
import { Box, Button, Card, CardContent, MenuItem, Stack, TextField, Typography, Alert } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import SectionTabs from "@/components/SectionTabs";
import DataTable from "@/components/DataTable";
import { KpiGrid } from "@/components/KpiCard";
import {
  addActivity, addContact, addOpportunity, deleteCrmPreset, deleteCrmViewVariant, exportCrmReport,
  fetchCrm, fetchCrmPresets, fetchCrmViewVariants, markActivityDone, saveCrmPreset, saveCrmViewVariant,
} from "@/services/crm";
import { formatMoney } from "@/utils/format";
import { useWorkspacePack } from "@/hooks/useWorkspacePack";

const STAGES = ["new", "qualified", "proposal", "negotiation", "won", "lost"];
const STAGE_LABELS: Record<string, string> = {
  new: "New", qualified: "Qualified", proposal: "Proposal",
  negotiation: "Negotiation", won: "Won", lost: "Lost",
};
const ACT_FILTERS = ["open", "done", "overdue", "due_today", "this_week", "all"] as const;
const REPORT_CATS = ["overview", "contacts", "opportunities", "activities", "pipeline"];
const RANGES = [
  { id: "today", label: "Today" },
  { id: "7d", label: "Last 7 days" },
  { id: "30d", label: "Last 30 days" },
  { id: "all", label: "All time" },
];
const FORMATS = ["excel", "word", "powerpoint", "csv", "json"];

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}

function normalizeStage(stage?: string) {
  const s = String(stage ?? "new").toLowerCase();
  return s === "lead" ? "new" : s;
}

/** Mirrors ui/crm_view.py — contacts, contact_id opps, due/done activities, exports. */
export default function CrmPage() {
  const qc = useQueryClient();
  const { terminology, term, process } = useWorkspacePack();
  const customersLabel = terminology.customer_plural || "Customers";
  const customerLabel = term("customer", "Customer");
  const stageLabels = {
    ...STAGE_LABELS,
    ...(process?.crm_stage_labels || {}),
  };
  const { data, isLoading } = useQuery({ queryKey: ["crm"], queryFn: fetchCrm });
  const presetsQ = useQuery({ queryKey: ["crm", "presets"], queryFn: fetchCrmPresets });
  const variantsQ = useQuery({ queryKey: ["crm", "view-variants"], queryFn: fetchCrmViewVariants });

  const [contactForm, setContactForm] = useState({ name: "", company: "", email: "", phone: "" });
  const [oppForm, setOppForm] = useState({
    title: "", stage: "new", value: 0, contact_id: "", expected_close: todayISO(),
  });
  const [actForm, setActForm] = useState({
    type: "todo", summary: "", opportunity_id: "", due_date: todayISO(),
  });
  const [actFilter, setActFilter] = useState<(typeof ACT_FILTERS)[number]>("open");
  const [stageFilter, setStageFilter] = useState("all");
  const [variantName, setVariantName] = useState("");
  const [variantId, setVariantId] = useState("");
  const [repCat, setRepCat] = useState("overview");
  const [repRange, setRepRange] = useState("30d");
  const [repFormat, setRepFormat] = useState("excel");
  const [presetName, setPresetName] = useState("");

  const [errMsg, setErrMsg] = useState("");
  const invalidate = () => qc.invalidateQueries({ queryKey: ["crm"] });
  const onErr = (err: unknown) => {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
    setErrMsg(String(detail || "Action failed."));
  };
  const contactMut = useMutation({
    mutationFn: () => addContact(contactForm),
    onSuccess: () => { invalidate(); setErrMsg(""); setContactForm({ name: "", company: "", email: "", phone: "" }); },
    onError: onErr,
  });
  const oppMut = useMutation({
    mutationFn: () => addOpportunity({
      title: oppForm.title,
      stage: oppForm.stage,
      value: oppForm.value,
      contact_id: oppForm.contact_id ? Number(oppForm.contact_id) : null,
      expected_close: oppForm.expected_close,
    }),
    onSuccess: () => {
      invalidate();
      setErrMsg("");
      setOppForm({ title: "", stage: "new", value: 0, contact_id: "", expected_close: todayISO() });
    },
    onError: onErr,
  });
  const actMut = useMutation({
    mutationFn: () => addActivity({
      type: actForm.type,
      summary: actForm.summary,
      opportunity_id: actForm.opportunity_id ? Number(actForm.opportunity_id) : null,
      due_date: actForm.due_date,
    }),
    onSuccess: () => {
      invalidate();
      setErrMsg("");
      setActForm({ type: "todo", summary: "", opportunity_id: "", due_date: todayISO() });
    },
    onError: onErr,
  });
  const doneMut = useMutation({
    mutationFn: markActivityDone,
    onSuccess: () => { invalidate(); setErrMsg(""); },
    onError: onErr,
  });
  const exportMut = useMutation({
    mutationFn: () => exportCrmReport({ category: repCat, range: repRange, format: repFormat }),
    onError: onErr,
  });
  const savePresetMut = useMutation({
    mutationFn: () => saveCrmPreset({ name: presetName, category: repCat, range: repRange, format: repFormat }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["crm", "presets"] }); setPresetName(""); setErrMsg(""); },
    onError: onErr,
  });
  const saveVariantMut = useMutation({
    mutationFn: () => saveCrmViewVariant({ name: variantName, stage: stageFilter, activity: actFilter }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["crm", "view-variants"] });
      setVariantName("");
      setErrMsg("");
    },
    onError: onErr,
  });

  const contacts = (data?.contacts as Record<string, unknown>[]) ?? [];
  const opportunities = (data?.opportunities as Record<string, unknown>[]) ?? [];
  const activities = (data?.activities as Record<string, unknown>[]) ?? [];
  const kpis = (data?.kpis as Record<string, number> | undefined) ?? {
    contacts: contacts.length,
    pipeline_open: 0,
    won: 0,
    activities_due: 0,
  };

  const byStage = useMemo(() => {
    const map: Record<string, Record<string, unknown>[]> = {};
    for (const s of STAGES) map[s] = [];
    for (const o of opportunities) {
      const normalized = normalizeStage((o as { stage?: string }).stage);
      (map[normalized] ?? map.new).push(o);
    }
    return map;
  }, [opportunities]);

  const filteredActs = useMemo(() => {
    const today = todayISO();
    const weekEnd = new Date();
    weekEnd.setDate(weekEnd.getDate() + 7);
    const weekEndISO = weekEnd.toISOString().slice(0, 10);
    return activities.filter((a) => {
      const status = String((a as { status?: string }).status ?? "open").toLowerCase();
      const due = String((a as { due_date?: string; date?: string }).due_date
        ?? (a as { date?: string }).date ?? "");
      if (actFilter === "all") return true;
      if (actFilter === "open") return status !== "done";
      if (actFilter === "done") return status === "done";
      if (status === "done") return false;
      if (actFilter === "overdue") return due && due < today;
      if (actFilter === "due_today") return due === today;
      if (actFilter === "this_week") return due >= today && due <= weekEndISO;
      return true;
    }).sort((a, b) => String((a as { due_date?: string }).due_date ?? "9999")
      .localeCompare(String((b as { due_date?: string }).due_date ?? "9999")));
  }, [activities, actFilter]);

  const contactLabel = (id: unknown) => {
    const c = contacts.find((x) => Number((x as { id?: number }).id) === Number(id));
    return c ? String((c as { name?: string }).name) : (id ? `#${id}` : "—");
  };

  return (
    <div>
      <PageHeader
        title={customersLabel === "Customers" ? "CRM" : customersLabel}
        subtitle={
          customersLabel === "Customers"
            ? "Partners, pipeline, activities, and exports."
            : `${customersLabel}, pipeline, activities, and exports.`
        }
      />
      {errMsg && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setErrMsg("")}>{errMsg}</Alert>}
      <KpiGrid items={[
        { label: customersLabel, value: String(kpis.contacts ?? contacts.length) },
        { label: "Pipeline (open)", value: formatMoney(Number(kpis.pipeline_open ?? 0)) },
        { label: "Won value", value: formatMoney(Number(kpis.won ?? 0)) },
        { label: "Activities due", value: String(kpis.activities_due ?? 0) },
      ]} />

      <SectionTabs tabs={[
        {
          id: "overview",
          label: "Overview",
          content: (
            <Stack spacing={2}>
              <Typography variant="body2" color="text.secondary">
                Manage {customerLabel.toLowerCase()} relationships, track opportunities through your sales pipeline, and log activities.
              </Typography>
              <Stack direction="row" spacing={1} flexWrap="wrap">
                {STAGES.map((s) => (
                  <Typography key={s} variant="caption" sx={{ mr: 1 }}>
                    {stageLabels[s]} ({(byStage[s] ?? []).length})
                  </Typography>
                ))}
              </Stack>
              <DataTable
                columns={[
                  { id: "type", label: "Type" },
                  { id: "summary", label: "Summary", render: (r) => String((r as { summary?: string; note?: string }).summary ?? (r as { note?: string }).note ?? "") },
                  { id: "due_date", label: "Due", render: (r) => String((r as { due_date?: string; date?: string }).due_date ?? (r as { date?: string }).date ?? "") },
                  { id: "status", label: "Status" },
                ]}
                rows={activities.slice(0, 8).map((a, i) => ({ ...a, id: (a as { id?: number }).id ?? i }))}
                loading={isLoading}
                groupBy={{
                  getKey: (r) => String((r as { type?: string }).type ?? "").toLowerCase() || "other",
                }}
              />
            </Stack>
          ),
        },
        {
          id: "partners",
          label: "Partners",
          content: (
            <Stack spacing={2}>
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle2" gutterBottom>Add contact</Typography>
                  <Stack direction="row" spacing={2} flexWrap="wrap">
                    <TextField label="Name" value={contactForm.name} onChange={(e) => setContactForm({ ...contactForm, name: e.target.value })} />
                    <TextField label="Company" value={contactForm.company} onChange={(e) => setContactForm({ ...contactForm, company: e.target.value })} />
                    <TextField label="Email" value={contactForm.email} onChange={(e) => setContactForm({ ...contactForm, email: e.target.value })} />
                    <TextField label="Phone" value={contactForm.phone} onChange={(e) => setContactForm({ ...contactForm, phone: e.target.value })} />
                    <Button variant="contained" onClick={() => contactMut.mutate()} disabled={!contactForm.name.trim()}>Add</Button>
                  </Stack>
                </CardContent>
              </Card>
              <DataTable
                columns={[
                  { id: "name", label: "Name" },
                  { id: "company", label: "Company" },
                  { id: "email", label: "Email" },
                  { id: "phone", label: "Phone" },
                  { id: "created_at", label: "Created" },
                ]}
                rows={contacts.map((c, i) => ({ ...c, id: (c as { id?: number }).id ?? i }))}
                groupBy={{
                  getKey: (r) => String((r as { company?: string }).company ?? "").trim() || "No company",
                }}
              />
            </Stack>
          ),
        },
        {
          id: "pipeline",
          label: "Pipeline",
          content: (
            <Stack spacing={2}>
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle2" gutterBottom>New opportunity</Typography>
                  <Stack direction="row" spacing={2} flexWrap="wrap">
                    <TextField label="Title" value={oppForm.title} onChange={(e) => setOppForm({ ...oppForm, title: e.target.value })} />
                    <TextField select label="Contact" value={oppForm.contact_id} onChange={(e) => setOppForm({ ...oppForm, contact_id: e.target.value })} sx={{ minWidth: 160 }}>
                      <MenuItem value="">—</MenuItem>
                      {contacts.map((c) => (
                        <MenuItem key={String((c as { id?: number }).id)} value={String((c as { id?: number }).id)}>
                          {String((c as { name?: string }).name)}
                        </MenuItem>
                      ))}
                    </TextField>
                    <TextField select label="Stage" value={oppForm.stage} onChange={(e) => setOppForm({ ...oppForm, stage: e.target.value })} sx={{ minWidth: 140 }}>
                      {STAGES.map((s) => <MenuItem key={s} value={s}>{stageLabels[s]}</MenuItem>)}
                    </TextField>
                    <TextField type="number" label="Value" value={oppForm.value} onChange={(e) => setOppForm({ ...oppForm, value: Number(e.target.value) })} />
                    <TextField type="date" label="Expected close" value={oppForm.expected_close} onChange={(e) => setOppForm({ ...oppForm, expected_close: e.target.value })} InputLabelProps={{ shrink: true }} />
                    <Button variant="contained" onClick={() => oppMut.mutate()} disabled={!oppForm.title.trim()}>Add deal</Button>
                  </Stack>
                </CardContent>
              </Card>
              <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(3, 1fr)", lg: "repeat(6, 1fr)" }, gap: 1 }}>
                {STAGES.filter((s) => stageFilter === "all" || stageFilter === s).map((stage) => (
                  <Card key={stage} variant="outlined" sx={{ minHeight: 120 }}>
                    <CardContent sx={{ p: 1.5 }}>
                      <Typography variant="caption" fontWeight={700} sx={{ textTransform: "uppercase" }}>{stageLabels[stage]}</Typography>
                      <Stack spacing={0.5} sx={{ mt: 1 }}>
                        {(byStage[stage] ?? []).map((o, i) => (
                          <Box key={i} sx={{ p: 1, bgcolor: "action.hover", borderRadius: 1 }}>
                            <Typography variant="body2" fontWeight={600}>{String((o as { title?: string }).title)}</Typography>
                            <Typography variant="caption">{formatMoney(Number((o as { value?: number }).value ?? 0))}</Typography>
                            <Typography variant="caption" display="block" color="text.secondary">
                              {contactLabel((o as { contact_id?: number }).contact_id)}
                            </Typography>
                          </Box>
                        ))}
                      </Stack>
                    </CardContent>
                  </Card>
                ))}
              </Box>
            </Stack>
          ),
        },
        {
          id: "activities",
          label: "Activities",
          content: (
            <Stack spacing={2}>
              <Stack direction="row" spacing={1} flexWrap="wrap" alignItems="center">
                <TextField select size="small" label="Stage filter" value={stageFilter} onChange={(e) => setStageFilter(e.target.value)} sx={{ minWidth: 140 }}>
                  <MenuItem value="all">All stages</MenuItem>
                  {STAGES.map((s) => <MenuItem key={s} value={s}>{stageLabels[s]}</MenuItem>)}
                </TextField>
                {ACT_FILTERS.map((f) => (
                  <Button key={f} size="small" variant={actFilter === f ? "contained" : "outlined"} onClick={() => setActFilter(f)}>
                    {f.replace("_", " ")}
                  </Button>
                ))}
              </Stack>
              <Stack direction="row" spacing={2} flexWrap="wrap" alignItems="center">
                <TextField size="small" label="View name" value={variantName} onChange={(e) => setVariantName(e.target.value)} />
                <Button size="small" variant="outlined" disabled={!variantName.trim()} onClick={() => saveVariantMut.mutate()}>Save view</Button>
                <TextField select size="small" label="Saved views" value={variantId} onChange={(e) => setVariantId(e.target.value)} sx={{ minWidth: 160 }}>
                  <MenuItem value="">Select…</MenuItem>
                  {(variantsQ.data ?? []).map((v) => (
                    <MenuItem key={v.id} value={String(v.id)}>{v.name}</MenuItem>
                  ))}
                </TextField>
                <Button
                  size="small"
                  variant="outlined"
                  disabled={!variantId}
                  onClick={() => {
                    const v = (variantsQ.data ?? []).find((x) => String(x.id) === variantId);
                    if (!v) return;
                    setStageFilter(v.stage || "all");
                    const act = (v.activity || "all") as (typeof ACT_FILTERS)[number];
                    if ((ACT_FILTERS as readonly string[]).includes(act)) setActFilter(act);
                  }}
                >
                  Apply view
                </Button>
                <Button
                  size="small"
                  variant="outlined"
                  color="error"
                  disabled={!variantId}
                  onClick={() => deleteCrmViewVariant(Number(variantId)).then(() => {
                    qc.invalidateQueries({ queryKey: ["crm", "view-variants"] });
                    setVariantId("");
                  })}
                >
                  Delete view
                </Button>
              </Stack>
              <Stack direction="row" spacing={2} flexWrap="wrap">
                <TextField select label="Type" value={actForm.type} onChange={(e) => setActForm({ ...actForm, type: e.target.value })} sx={{ minWidth: 120 }}>
                  {["todo", "call", "email", "meeting"].map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
                </TextField>
                <TextField select label="Opportunity" value={actForm.opportunity_id} onChange={(e) => setActForm({ ...actForm, opportunity_id: e.target.value })} sx={{ minWidth: 180 }}>
                  <MenuItem value="">—</MenuItem>
                  {opportunities.map((o) => (
                    <MenuItem key={String((o as { id?: number }).id)} value={String((o as { id?: number }).id)}>
                      {String((o as { title?: string }).title)}
                    </MenuItem>
                  ))}
                </TextField>
                <TextField label="Summary" value={actForm.summary} onChange={(e) => setActForm({ ...actForm, summary: e.target.value })} sx={{ minWidth: 200 }} />
                <TextField type="date" label="Due date" value={actForm.due_date} onChange={(e) => setActForm({ ...actForm, due_date: e.target.value })} InputLabelProps={{ shrink: true }} />
                <Button variant="contained" onClick={() => actMut.mutate()} disabled={!actForm.summary.trim()}>Schedule</Button>
              </Stack>
              <DataTable
                columns={[
                  { id: "type", label: "Type" },
                  { id: "summary", label: "Summary", render: (r) => String((r as { summary?: string; note?: string }).summary ?? (r as { note?: string }).note ?? "") },
                  { id: "due_date", label: "Due", render: (r) => String((r as { due_date?: string; date?: string }).due_date ?? (r as { date?: string }).date ?? "") },
                  { id: "status", label: "Status" },
                  { id: "owner", label: "Owner" },
                  {
                    id: "actions", label: "",
                    render: (r) => String((r as { status?: string }).status ?? "open") !== "done" ? (
                      <Button size="small" onClick={() => doneMut.mutate(Number((r as { id: number }).id))}>Mark done</Button>
                    ) : null,
                  },
                ]}
                rows={filteredActs.map((a, i) => ({ ...a, id: (a as { id?: number }).id ?? i }))}
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
            </Stack>
          ),
        },
        {
          id: "reports",
          label: "Reports",
          content: (
            <Stack spacing={2}>
              <Stack direction="row" spacing={2} flexWrap="wrap" alignItems="center">
                <TextField select size="small" label="Category" value={repCat} onChange={(e) => setRepCat(e.target.value)} sx={{ minWidth: 160 }}>
                  {REPORT_CATS.map((c) => <MenuItem key={c} value={c}>{c}</MenuItem>)}
                </TextField>
                <TextField select size="small" label="Range" value={repRange} onChange={(e) => setRepRange(e.target.value)} sx={{ minWidth: 140 }}>
                  {RANGES.map((r) => <MenuItem key={r.id} value={r.id}>{r.label}</MenuItem>)}
                </TextField>
                <TextField select size="small" label="Format" value={repFormat} onChange={(e) => setRepFormat(e.target.value)} sx={{ minWidth: 140 }}>
                  {FORMATS.map((f) => <MenuItem key={f} value={f}>{f}</MenuItem>)}
                </TextField>
                <Button variant="contained" onClick={() => exportMut.mutate()} disabled={exportMut.isPending}>Export</Button>
              </Stack>
              <Stack direction="row" spacing={2} flexWrap="wrap" alignItems="center">
                <TextField size="small" label="Preset name" value={presetName} onChange={(e) => setPresetName(e.target.value)} />
                <Button variant="outlined" disabled={!presetName.trim()} onClick={() => savePresetMut.mutate()}>Save preset</Button>
                {(presetsQ.data ?? []).map((pr) => (
                  <Button
                    key={pr.id}
                    size="small"
                    variant="outlined"
                    onClick={() => {
                      setRepCat(pr.category);
                      setRepRange(pr.range);
                      setRepFormat(pr.format);
                    }}
                    onContextMenu={(e) => {
                      e.preventDefault();
                      deleteCrmPreset(pr.id).then(() => qc.invalidateQueries({ queryKey: ["crm", "presets"] }));
                    }}
                  >
                    {pr.name}
                  </Button>
                ))}
              </Stack>
              <DataTable
                columns={[
                  { id: "stage", label: "Stage" },
                  { id: "count", label: "Deals", align: "right" },
                  { id: "value", label: "Value", align: "right", render: (r) => formatMoney(Number((r as { value?: number }).value ?? 0)) },
                ]}
                rows={STAGES.map((stage) => ({
                  id: stage,
                  stage: stageLabels[stage],
                  count: (byStage[stage] ?? []).length,
                  value: (byStage[stage] ?? []).reduce((s, o) => s + Number((o as { value?: number }).value ?? 0), 0),
                }))}
              />
            </Stack>
          ),
        },
      ]} syncUrl />
    </div>
  );
}
