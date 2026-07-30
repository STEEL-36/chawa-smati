/**
 * Full Business Platform Studio — additive config editors.
 * Empty config = production-identical behaviour (retail no-op).
 */
import { useEffect, useMemo, useState } from "react";
import {
  Alert, Box, Button, Checkbox, Chip, Divider, FormControlLabel, MenuItem,
  Stack, Switch, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import SectionTabs from "@/components/SectionTabs";
import {
  cloneIndustryWorkflow,
  createPlatformApproval,
  createPlatformEvent,
  createPlatformResource,
  decidePlatformApproval,
  EffectiveProcess,
  exportProcessBundle,
  fetchEffectiveProcess,
  fetchPlatformApprovals,
  fetchPlatformCatalog,
  fetchPlatformOutbox,
  fetchPlatformResources,
  fetchPlatformSchedule,
  fetchPlatformSnapshot,
  importProcessBundle,
  ProcessStage,
  renderPlatformDocument,
  savePlatformNamespace,
  saveWorkflowDefinition,
} from "@/services/platform";
import { apiErrorMessage } from "@/utils/format";

const DASH_WIDGETS = [
  "margin", "avg_order", "stock", "sales_count", "expenses_count",
  "open_jobs", "pipeline", "production_status", "subscriptions",
];

const RESOURCE_TYPES = [
  "employee", "technician", "doctor", "vehicle", "printer",
  "machine", "room", "chair", "equipment", "other",
];

const DOC_KINDS = [
  "quotation", "work_order", "repair_order", "treatment_sheet", "delivery_note",
  "job_completion_report", "installation_report", "production_order", "service_report",
];

const TRIGGERS = [
  "job_completed", "job_stage_entered", "appointment_finished", "invoice_paid",
  "customer_created", "service_started", "stock_below_minimum", "subscription_renewed",
];

const ACTIONS = [
  "generate_invoice", "consume_materials", "send_notification", "create_task",
  "assign_technician", "schedule_follow_up", "send_email", "send_sms", "webhook", "queue_background_job",
];

function slugify(s: string) {
  return s.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 48) || "stage";
}

export default function PlatformStudio() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const snapQ = useQuery({ queryKey: ["platform", "snapshot"], queryFn: fetchPlatformSnapshot });
  const processQ = useQuery({ queryKey: ["platform", "workflow", "effective"], queryFn: fetchEffectiveProcess });
  const catalogQ = useQuery({ queryKey: ["platform", "catalog"], queryFn: fetchPlatformCatalog });
  const resourcesQ = useQuery({ queryKey: ["platform", "resources"], queryFn: () => fetchPlatformResources() });
  const scheduleQ = useQuery({ queryKey: ["platform", "schedule"], queryFn: () => fetchPlatformSchedule() });
  const approvalsQ = useQuery({ queryKey: ["platform", "approvals"], queryFn: () => fetchPlatformApprovals() });
  const outboxQ = useQuery({ queryKey: ["platform", "outbox"], queryFn: () => fetchPlatformOutbox(30) });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["platform"] });
    qc.invalidateQueries({ queryKey: ["settings", "workspace"] });
  };

  const toast = (ok: string) => { setMsg(ok); setErr(""); };
  const fail = (e: unknown) => { setErr(apiErrorMessage(e)); setMsg(""); };

  // ── Workflow designer local state ─────────────────────────────────────────
  const [stages, setStages] = useState<ProcessStage[]>([]);
  const [transitions, setTransitions] = useState<Record<string, string>>({});
  const [processLabel, setProcessLabel] = useState("Custom Workflow");
  const [initialStage, setInitialStage] = useState("");
  const [designerOn, setDesignerOn] = useState(false);

  useEffect(() => {
    const p = processQ.data as EffectiveProcess | undefined;
    if (!p) return;
    setProcessLabel(String(p.label || "Custom Workflow"));
    setStages([...(p.stages || [])]);
    setInitialStage(String(p.initial_stage || p.stages?.[0]?.id || ""));
    const tmap: Record<string, string> = {};
    Object.entries(p.transitions || {}).forEach(([from, nexts]) => {
      tmap[from] = (nexts || []).join(", ");
    });
    setTransitions(tmap);
    setDesignerOn(Boolean(p.designer || (snapQ.data as { workflow_definition?: { enabled?: boolean } })?.workflow_definition?.enabled));
  }, [processQ.data, snapQ.data]);

  const saveWorkflowMut = useMutation({
    mutationFn: async () => {
      const trans: Record<string, string[]> = {};
      Object.entries(transitions).forEach(([k, v]) => {
        trans[k] = v.split(",").map((s) => s.trim()).filter(Boolean);
      });
      const override = {
        enabled: true,
        key: "custom",
        label: processLabel,
        entity: (processQ.data as EffectiveProcess)?.entity || "job_card",
        stages,
        transitions: trans,
        initial_stage: initialStage || stages[0]?.id || null,
        terminal_stages: stages.filter((s) => !(trans[s.id] || []).length).map((s) => s.id),
        checklists: (processQ.data as EffectiveProcess)?.checklists || {},
        automations: (processQ.data as EffectiveProcess)?.automations || [],
      };
      return saveWorkflowDefinition({ enabled: true, source: "custom", override });
    },
    onSuccess: () => { invalidate(); toast("Workflow designer saved."); },
    onError: fail,
  });

  // ── Automations ───────────────────────────────────────────────────────────
  const autoRules = useMemo(
    () => ((snapQ.data as { automation_rules?: { rules?: Array<Record<string, unknown>> } })?.automation_rules?.rules || []),
    [snapQ.data],
  );
  const [autoForm, setAutoForm] = useState({ name: "", when: "job_completed", action: "send_notification", message: "done" });

  const saveAutoMut = useMutation({
    mutationFn: async () => {
      const rules = [...autoRules];
      rules.push({
        id: `rule_${Date.now()}`,
        name: autoForm.name || autoForm.when,
        enabled: true,
        when: autoForm.when,
        conditions: [],
        then: [{ action: autoForm.action, params: { message_key: autoForm.message, message: autoForm.message, subject: autoForm.message } }],
      });
      return savePlatformNamespace("automation_rules", { rules });
    },
    onSuccess: () => { invalidate(); setAutoForm({ name: "", when: "job_completed", action: "send_notification", message: "done" }); toast("Automation rule added."); },
    onError: fail,
  });

  // ── Custom fields ─────────────────────────────────────────────────────────
  const fields = useMemo(
    () => ((snapQ.data as { custom_field_defs?: { fields?: Array<Record<string, unknown>> } })?.custom_field_defs?.fields || []),
    [snapQ.data],
  );
  const [fieldForm, setFieldForm] = useState({ key: "", label: "", entity_type: "job_card", field_type: "text" });
  const saveFieldMut = useMutation({
    mutationFn: async () => {
      const next = [...fields, {
        key: fieldForm.key || slugify(fieldForm.label),
        label: fieldForm.label || fieldForm.key,
        entity_type: fieldForm.entity_type,
        field_type: fieldForm.field_type,
        required: false,
        options: [],
      }];
      return savePlatformNamespace("custom_field_defs", { fields: next });
    },
    onSuccess: () => { invalidate(); setFieldForm({ key: "", label: "", entity_type: "job_card", field_type: "text" }); toast("Custom field added."); },
    onError: fail,
  });

  // ── Documents ─────────────────────────────────────────────────────────────
  const templates = useMemo(
    () => ((snapQ.data as { document_templates?: { templates?: Array<Record<string, unknown>> } })?.document_templates?.templates || []),
    [snapQ.data],
  );
  const [docForm, setDocForm] = useState({ kind: "work_order", name: "", header: "", body_html: "", footer: "" });
  const saveDocMut = useMutation({
    mutationFn: async () => {
      const next = [
        ...templates.filter((t) => t.kind !== docForm.kind),
        {
          id: docForm.kind,
          kind: docForm.kind,
          name: docForm.name || docForm.kind.replace(/_/g, " "),
          enabled: true,
          header: docForm.header,
          body_html: docForm.body_html,
          footer: docForm.footer,
          use_invoice_pdf_engine: true,
        },
      ];
      return savePlatformNamespace("document_templates", { templates: next });
    },
    onSuccess: () => { invalidate(); toast("Document template saved."); },
    onError: fail,
  });

  // ── Business rules ────────────────────────────────────────────────────────
  const bizRules = useMemo(
    () => ((snapQ.data as { business_rules?: { rules?: Array<Record<string, unknown>> } })?.business_rules?.rules || []),
    [snapQ.data],
  );
  const [ruleForm, setRuleForm] = useState({ name: "", field: "invoice_total", op: "gt", value: "1000", then: "require_manager_approval" });
  const saveRuleMut = useMutation({
    mutationFn: async () => {
      const next = [...bizRules, {
        id: `br_${Date.now()}`,
        name: ruleForm.name || "Rule",
        enabled: true,
        when: [{ field: ruleForm.field, op: ruleForm.op, value: Number.isNaN(Number(ruleForm.value)) ? ruleForm.value : Number(ruleForm.value) }],
        then: [{ action: ruleForm.then }],
      }];
      return savePlatformNamespace("business_rules", { rules: next });
    },
    onSuccess: () => { invalidate(); toast("Business rule added."); },
    onError: fail,
  });

  // ── Dashboard layout ──────────────────────────────────────────────────────
  const layout = (snapQ.data as { dashboard_layout?: { enabled?: boolean; widgets?: string[] } })?.dashboard_layout;
  const [layoutOn, setLayoutOn] = useState(false);
  const [widgets, setWidgets] = useState<string[]>([]);
  useEffect(() => {
    setLayoutOn(Boolean(layout?.enabled));
    setWidgets([...(layout?.widgets || [])]);
  }, [layout?.enabled, JSON.stringify(layout?.widgets || [])]);

  const saveLayoutMut = useMutation({
    mutationFn: () => savePlatformNamespace("dashboard_layout", { enabled: layoutOn, widgets, saved: [] }),
    onSuccess: () => { invalidate(); toast("Dashboard layout saved."); },
    onError: fail,
  });

  // ── Approvals flows ───────────────────────────────────────────────────────
  const flows = useMemo(
    () => ((snapQ.data as { approval_flows?: { flows?: Array<Record<string, unknown>> } })?.approval_flows?.flows || []),
    [snapQ.data],
  );
  const [flowForm, setFlowForm] = useState({ id: "", name: "", mode: "sequential" });
  const saveFlowMut = useMutation({
    mutationFn: async () => {
      const id = flowForm.id || slugify(flowForm.name);
      const next = [
        ...flows.filter((f) => f.id !== id),
        { id, name: flowForm.name || id, mode: flowForm.mode, steps: [{ role: "manager" }], enabled: true },
      ];
      return savePlatformNamespace("approval_flows", { flows: next });
    },
    onSuccess: () => { invalidate(); toast("Approval flow saved."); },
    onError: fail,
  });

  // ── Resources / schedule forms ────────────────────────────────────────────
  const [resForm, setResForm] = useState({ name: "", resource_type: "technician", code: "" });
  const [evForm, setEvForm] = useState({ title: "", event_type: "appointment", starts_at: "" });

  const entityTypes = ((catalogQ.data as { custom_fields?: { entity_types?: string[] } })?.custom_fields?.entity_types
    || ["customer", "product", "job_card", "invoice", "opportunity"]);

  const tabs = [
    {
      id: "overview",
      label: "Overview",
      content: (
        <Stack spacing={2}>
          <Typography variant="body2" color="text.secondary">
            Configure workflows, automations, forms, documents, approvals, schedule, resources, analytics, and rules.
            Leave everything empty to keep production Retail behaviour unchanged.
          </Typography>
          <Alert severity="info">
            Effective process: <strong>{processQ.data?.label || "Retail (disabled)"}</strong>
            <Typography variant="caption" display="block" sx={{ mt: 0.5 }}>
              {(processQ.data?.stages || []).map((s) => s.label).join(" → ") || "No stage gates"}
            </Typography>
          </Alert>
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Button size="small" variant="outlined" onClick={async () => {
              try { await cloneIndustryWorkflow(); invalidate(); toast("Industry workflow cloned into designer."); }
              catch (e) { fail(e); }
            }}>Clone industry → designer</Button>
            <Button size="small" variant="outlined" onClick={async () => {
              try {
                await saveWorkflowDefinition({ enabled: false, source: "none", override: null });
                invalidate(); toast("Designer reset to industry/retail defaults.");
              } catch (e) { fail(e); }
            }}>Reset designer</Button>
            <Button size="small" variant="outlined" onClick={async () => {
              try {
                const bundle = await exportProcessBundle();
                await navigator.clipboard.writeText(JSON.stringify(bundle, null, 2));
                toast("Bundle copied to clipboard.");
              } catch (e) { fail(e); }
            }}>Export template</Button>
            <Button size="small" variant="outlined" onClick={async () => {
              try {
                const text = await navigator.clipboard.readText();
                await importProcessBundle(JSON.parse(text), true);
                invalidate();
                qc.invalidateQueries({ queryKey: ["settings", "services"] });
                toast("Bundle imported.");
              } catch (e) { fail(e); }
            }}>Import clipboard</Button>
          </Stack>
          <Typography variant="caption" color="text.secondary">
            Automations {autoRules.length} · Fields {fields.length} · Docs {templates.length} ·
            Approvals {flows.length} · Rules {bizRules.length} · Resources {(resourcesQ.data || []).length} ·
            Events {(scheduleQ.data || []).length}
          </Typography>
        </Stack>
      ),
    },
    {
      id: "workflow",
      label: "Workflow Designer",
      content: (
        <Stack spacing={2}>
          <FormControlLabel
            control={<Switch checked={designerOn} onChange={(e) => setDesignerOn(e.target.checked)} />}
            label="Enable custom workflow designer for this workspace"
          />
          <TextField size="small" label="Process label" value={processLabel} onChange={(e) => setProcessLabel(e.target.value)} fullWidth />
          <TextField
            select size="small" label="Initial stage" value={initialStage}
            onChange={(e) => setInitialStage(e.target.value)} fullWidth
          >
            {stages.map((s) => <MenuItem key={s.id} value={s.id}>{s.label}</MenuItem>)}
          </TextField>
          <Divider />
          <Typography variant="subtitle2">Stages</Typography>
          {stages.map((s, idx) => (
            <Stack key={s.id} direction={{ xs: "column", sm: "row" }} spacing={1} alignItems="center">
              <TextField size="small" label="ID" value={s.id} sx={{ width: 140 }}
                onChange={(e) => {
                  const next = [...stages];
                  next[idx] = { ...s, id: slugify(e.target.value) };
                  setStages(next);
                }}
              />
              <TextField size="small" label="Label" value={s.label} sx={{ flex: 1 }}
                onChange={(e) => {
                  const next = [...stages];
                  next[idx] = { ...s, label: e.target.value };
                  setStages(next);
                }}
              />
              <TextField size="small" label="Colour" value={s.colour || "#64748b"} sx={{ width: 110 }}
                onChange={(e) => {
                  const next = [...stages];
                  next[idx] = { ...s, colour: e.target.value };
                  setStages(next);
                }}
              />
              <TextField size="small" type="number" label="Mins" value={s.estimated_duration_minutes ?? ""}
                sx={{ width: 90 }}
                onChange={(e) => {
                  const next = [...stages];
                  next[idx] = { ...s, estimated_duration_minutes: e.target.value ? Number(e.target.value) : null };
                  setStages(next);
                }}
              />
              <FormControlLabel
                control={<Checkbox size="small" checked={Boolean(s.optional)} onChange={(e) => {
                  const next = [...stages];
                  next[idx] = { ...s, optional: e.target.checked };
                  setStages(next);
                }} />}
                label="Opt"
              />
              <Button size="small" color="error" onClick={() => setStages(stages.filter((_, i) => i !== idx))}>Remove</Button>
            </Stack>
          ))}
          <Button size="small" variant="outlined" onClick={() => {
            const id = `stage_${stages.length + 1}`;
            setStages([...stages, { id, label: `Stage ${stages.length + 1}`, colour: "#64748b" }]);
            setTransitions({ ...transitions, [id]: "" });
          }}>Add stage</Button>
          <Divider />
          <Typography variant="subtitle2">Transitions (comma-separated next stage IDs)</Typography>
          {stages.map((s) => (
            <TextField
              key={s.id}
              size="small"
              label={`${s.label} →`}
              value={transitions[s.id] || ""}
              onChange={(e) => setTransitions({ ...transitions, [s.id]: e.target.value })}
              fullWidth
              helperText={`From ${s.id}`}
            />
          ))}
          <Button variant="contained" disabled={saveWorkflowMut.isPending || !designerOn}
            onClick={() => saveWorkflowMut.mutate()}>
            Save workflow
          </Button>
          {!designerOn && (
            <Typography variant="caption" color="text.secondary">
              Turn on the designer switch, or use “Clone industry → designer” on Overview first.
            </Typography>
          )}
        </Stack>
      ),
    },
    {
      id: "automations",
      label: "Automations",
      content: (
        <Stack spacing={2}>
          <Typography variant="body2" color="text.secondary">WHEN → THEN rules. Empty = no extra automations.</Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
            <TextField size="small" label="Name" value={autoForm.name} onChange={(e) => setAutoForm({ ...autoForm, name: e.target.value })} />
            <TextField select size="small" label="When" value={autoForm.when} onChange={(e) => setAutoForm({ ...autoForm, when: e.target.value })} sx={{ minWidth: 180 }}>
              {TRIGGERS.map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
            </TextField>
            <TextField select size="small" label="Then" value={autoForm.action} onChange={(e) => setAutoForm({ ...autoForm, action: e.target.value })} sx={{ minWidth: 180 }}>
              {ACTIONS.map((a) => <MenuItem key={a} value={a}>{a}</MenuItem>)}
            </TextField>
            <TextField size="small" label="Message / subject" value={autoForm.message} onChange={(e) => setAutoForm({ ...autoForm, message: e.target.value })} />
            <Button variant="contained" onClick={() => saveAutoMut.mutate()}>Add</Button>
          </Stack>
          <Stack spacing={0.5}>
            {autoRules.map((r) => (
              <Chip key={String(r.id)} label={`${r.name || r.id}: ${r.when} → ${((r.then as Array<{ action?: string }>) || [])[0]?.action || "?"}`}
                onDelete={async () => {
                  try {
                    await savePlatformNamespace("automation_rules", { rules: autoRules.filter((x) => x.id !== r.id) });
                    invalidate(); toast("Rule removed.");
                  } catch (e) { fail(e); }
                }}
              />
            ))}
            {!autoRules.length && <Typography variant="caption" color="text.secondary">No rules yet.</Typography>}
          </Stack>
          <Divider />
          <Typography variant="subtitle2">Delivery outbox</Typography>
          {(outboxQ.data || []).slice(0, 8).map((o) => (
            <Typography key={String(o._file)} variant="caption" display="block">
              {String(o.channel)} · {String(o.status)} · {String(o.created_at || "")}
            </Typography>
          ))}
        </Stack>
      ),
    },
    {
      id: "fields",
      label: "Custom Fields",
      content: (
        <Stack spacing={2}>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
            <TextField size="small" label="Label" value={fieldForm.label} onChange={(e) => setFieldForm({ ...fieldForm, label: e.target.value })} />
            <TextField size="small" label="Key" value={fieldForm.key} onChange={(e) => setFieldForm({ ...fieldForm, key: e.target.value })} placeholder="auto from label" />
            <TextField select size="small" label="Entity" value={fieldForm.entity_type} onChange={(e) => setFieldForm({ ...fieldForm, entity_type: e.target.value })} sx={{ minWidth: 140 }}>
              {entityTypes.map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
            </TextField>
            <TextField select size="small" label="Type" value={fieldForm.field_type} onChange={(e) => setFieldForm({ ...fieldForm, field_type: e.target.value })} sx={{ minWidth: 120 }}>
              {["text", "number", "date", "select", "boolean"].map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
            </TextField>
            <Button variant="contained" onClick={() => saveFieldMut.mutate()}>Add field</Button>
          </Stack>
          {fields.map((f) => (
            <Chip key={String(f.key)} label={`${f.entity_type}.${f.key} (${f.label})`}
              onDelete={async () => {
                try {
                  await savePlatformNamespace("custom_field_defs", { fields: fields.filter((x) => x.key !== f.key) });
                  invalidate(); toast("Field removed.");
                } catch (e) { fail(e); }
              }}
            />
          ))}
        </Stack>
      ),
    },
    {
      id: "documents",
      label: "Documents",
      content: (
        <Stack spacing={2}>
          <TextField select size="small" label="Kind" value={docForm.kind} onChange={(e) => setDocForm({ ...docForm, kind: e.target.value })} fullWidth>
            {DOC_KINDS.map((k) => <MenuItem key={k} value={k}>{k}</MenuItem>)}
          </TextField>
          <TextField size="small" label="Name" value={docForm.name} onChange={(e) => setDocForm({ ...docForm, name: e.target.value })} fullWidth />
          <TextField size="small" label="Header" value={docForm.header} onChange={(e) => setDocForm({ ...docForm, header: e.target.value })} fullWidth />
          <TextField size="small" label="Body (supports {{placeholders}})" value={docForm.body_html} onChange={(e) => setDocForm({ ...docForm, body_html: e.target.value })} fullWidth multiline minRows={4} />
          <TextField size="small" label="Footer" value={docForm.footer} onChange={(e) => setDocForm({ ...docForm, footer: e.target.value })} fullWidth />
          <Stack direction="row" spacing={1}>
            <Button variant="contained" onClick={() => saveDocMut.mutate()}>Save template</Button>
            <Button variant="outlined" onClick={async () => {
              try {
                const r = await renderPlatformDocument(docForm.kind, docForm.name || docForm.kind, { customer: "Sample", notes: "Preview" });
                toast(`PDF rendered: ${r.path}`);
              } catch (e) { fail(e); }
            }}>Render sample PDF</Button>
          </Stack>
          {templates.map((t) => <Chip key={String(t.id)} label={`${t.kind}: ${t.name}`} />)}
        </Stack>
      ),
    },
    {
      id: "approvals",
      label: "Approvals",
      content: (
        <Stack spacing={2}>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
            <TextField size="small" label="Flow name" value={flowForm.name} onChange={(e) => setFlowForm({ ...flowForm, name: e.target.value })} />
            <TextField select size="small" label="Mode" value={flowForm.mode} onChange={(e) => setFlowForm({ ...flowForm, mode: e.target.value })} sx={{ minWidth: 140 }}>
              {["sequential", "parallel", "auto"].map((m) => <MenuItem key={m} value={m}>{m}</MenuItem>)}
            </TextField>
            <Button variant="contained" onClick={() => saveFlowMut.mutate()}>Save flow</Button>
            <Button variant="outlined" onClick={async () => {
              try {
                const flowId = String(flows[0]?.id || "");
                await createPlatformApproval({ title: "Sample approval", flow_id: flowId, related_type: "manual" });
                invalidate(); toast("Approval request created.");
              } catch (e) { fail(e); }
            }}>Create sample request</Button>
          </Stack>
          {flows.map((f) => <Chip key={String(f.id)} label={`${f.name} (${f.mode})`} />)}
          <Divider />
          {(approvalsQ.data || []).map((a) => (
            <Stack key={String(a.id)} direction="row" spacing={1} alignItems="center">
              <Typography variant="body2" sx={{ flex: 1 }}>#{String(a.id)} {String(a.title)} — {String(a.status)}</Typography>
              {a.status === "pending" && (
                <>
                  <Button size="small" onClick={async () => { try { await decidePlatformApproval(Number(a.id), "approved"); invalidate(); } catch (e) { fail(e); } }}>Approve</Button>
                  <Button size="small" color="error" onClick={async () => { try { await decidePlatformApproval(Number(a.id), "rejected"); invalidate(); } catch (e) { fail(e); } }}>Reject</Button>
                </>
              )}
            </Stack>
          ))}
        </Stack>
      ),
    },
    {
      id: "schedule",
      label: "Schedule & Resources",
      content: (
        <Stack spacing={2}>
          <Typography variant="subtitle2">Resources</Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
            <TextField size="small" label="Name" value={resForm.name} onChange={(e) => setResForm({ ...resForm, name: e.target.value })} />
            <TextField select size="small" label="Type" value={resForm.resource_type} onChange={(e) => setResForm({ ...resForm, resource_type: e.target.value })} sx={{ minWidth: 140 }}>
              {RESOURCE_TYPES.map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
            </TextField>
            <TextField size="small" label="Code" value={resForm.code} onChange={(e) => setResForm({ ...resForm, code: e.target.value })} />
            <Button variant="contained" onClick={async () => {
              try { await createPlatformResource(resForm); setResForm({ name: "", resource_type: "technician", code: "" }); invalidate(); toast("Resource created."); }
              catch (e) { fail(e); }
            }}>Add</Button>
          </Stack>
          <Stack direction="row" spacing={1} flexWrap="wrap">
            {(resourcesQ.data || []).map((r) => <Chip key={String(r.id)} label={`${r.resource_type}: ${r.name}`} />)}
          </Stack>
          <Divider />
          <Typography variant="subtitle2">Schedule</Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
            <TextField size="small" label="Title" value={evForm.title} onChange={(e) => setEvForm({ ...evForm, title: e.target.value })} />
            <TextField size="small" label="Type" value={evForm.event_type} onChange={(e) => setEvForm({ ...evForm, event_type: e.target.value })} />
            <TextField size="small" type="datetime-local" label="Starts" InputLabelProps={{ shrink: true }} value={evForm.starts_at}
              onChange={(e) => setEvForm({ ...evForm, starts_at: e.target.value })} />
            <Button variant="contained" onClick={async () => {
              try {
                await createPlatformEvent({
                  title: evForm.title,
                  event_type: evForm.event_type,
                  starts_at: evForm.starts_at ? new Date(evForm.starts_at).toISOString() : null,
                });
                setEvForm({ title: "", event_type: "appointment", starts_at: "" });
                invalidate(); toast("Event scheduled.");
              } catch (e) { fail(e); }
            }}>Schedule</Button>
          </Stack>
          {(scheduleQ.data || []).slice(0, 12).map((e) => (
            <Typography key={String(e.id)} variant="caption" display="block">
              {String(e.event_type)} · {String(e.title)} · {String(e.starts_at || "unscheduled")}
            </Typography>
          ))}
        </Stack>
      ),
    },
    {
      id: "analytics",
      label: "Analytics",
      content: (
        <Stack spacing={2}>
          <FormControlLabel
            control={<Switch checked={layoutOn} onChange={(e) => setLayoutOn(e.target.checked)} />}
            label="Use custom dashboard widget order"
          />
          <Typography variant="body2" color="text.secondary">Toggle widgets (order = priority). Disabled = industry/retail defaults.</Typography>
          <Stack direction="row" spacing={1} flexWrap="wrap">
            {DASH_WIDGETS.map((w) => (
              <Chip
                key={w}
                label={w}
                color={widgets.includes(w) ? "primary" : "default"}
                variant={widgets.includes(w) ? "filled" : "outlined"}
                onClick={() => {
                  setWidgets((prev) => prev.includes(w) ? prev.filter((x) => x !== w) : [...prev, w]);
                }}
              />
            ))}
          </Stack>
          <Typography variant="caption">Order: {widgets.join(" → ") || "(default)"}</Typography>
          <Button variant="contained" onClick={() => saveLayoutMut.mutate()}>Save dashboard layout</Button>
        </Stack>
      ),
    },
    {
      id: "rules",
      label: "Business Rules",
      content: (
        <Stack spacing={2}>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1} flexWrap="wrap">
            <TextField size="small" label="Name" value={ruleForm.name} onChange={(e) => setRuleForm({ ...ruleForm, name: e.target.value })} />
            <TextField size="small" label="Field" value={ruleForm.field} onChange={(e) => setRuleForm({ ...ruleForm, field: e.target.value })} />
            <TextField select size="small" label="Op" value={ruleForm.op} onChange={(e) => setRuleForm({ ...ruleForm, op: e.target.value })} sx={{ width: 100 }}>
              {["eq", "neq", "gt", "lt", "in", "exists"].map((o) => <MenuItem key={o} value={o}>{o}</MenuItem>)}
            </TextField>
            <TextField size="small" label="Value" value={ruleForm.value} onChange={(e) => setRuleForm({ ...ruleForm, value: e.target.value })} />
            <TextField size="small" label="Then action" value={ruleForm.then} onChange={(e) => setRuleForm({ ...ruleForm, then: e.target.value })} />
            <Button variant="contained" onClick={() => saveRuleMut.mutate()}>Add rule</Button>
          </Stack>
          {bizRules.map((r) => (
            <Chip key={String(r.id)} label={String(r.name)}
              onDelete={async () => {
                try {
                  await savePlatformNamespace("business_rules", { rules: bizRules.filter((x) => x.id !== r.id) });
                  invalidate(); toast("Rule removed.");
                } catch (e) { fail(e); }
              }}
            />
          ))}
        </Stack>
      ),
    },
  ];

  return (
    <Box>
      {err && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setErr("")}>{err}</Alert>}
      {msg && <Alert severity="success" sx={{ mb: 2 }} onClose={() => setMsg("")}>{msg}</Alert>}
      <SectionTabs tabs={tabs} />
    </Box>
  );
}
