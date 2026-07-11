import { useMemo, useState } from "react";
import {
  Alert, Box, Button, Card, CardContent, Checkbox, Divider, FormControlLabel,
  Grid, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as RouterLink } from "react-router-dom";
import PageHeader from "@/components/PageHeader";
import { KpiGrid } from "@/components/KpiCard";
import {
  approveClaim, approveDiscount, approveLeave, approveTransfer,
  fetchManagerApprovals, fetchManagerOps, rejectClaim, rejectDiscount, rejectLeave, rejectTransfer,
  saveManagerOps,
} from "@/services/manager";
import { fetchOweOwedSummary } from "@/services/accounts";
import { fetchEmployees } from "@/services/hr";
import { fetchLowStock } from "@/services/dashboard";
import { useAuthStore } from "@/store/authStore";
import { formatMoney } from "@/utils/format";
import {
  invalidateAfterClaim,
  invalidateAfterInventory,
  invalidateAfterLeave,
  invalidateAfterSale,
} from "@/utils/queryInvalidation";
import ReportsPage from "@/pages/ReportsPage";

const CHECKLIST_LABELS = [
  "Critical approvals reviewed",
  "SLA breaches escalated",
  "Low stock exceptions reviewed",
  "Overdue receivables follow-up initiated",
  "Team leave/claims backlog triaged",
];

type OpsStore = {
  checklist?: Record<string, boolean>;
  handover_log?: Array<{ at?: string; by?: string; stage?: string; note?: string }>;
  decision_log?: Array<{ at?: string; by?: string; kind?: string; label?: string; decision?: string; reason?: string }>;
  assignments?: Record<string, string>;
};

function itemKey(kind: string, label: string): string {
  return `${kind}|${label}`.trim().toLowerCase();
}

function getAssignedOwner(assignments: Record<string, string> | undefined, key: string): string {
  const v = assignments?.[key];
  return v && v !== "none" && v !== "null" ? String(v) : "unassigned";
}

function resolveOwner(
  kind: string,
  label: string,
  createdAt: string | undefined,
  assignments: Record<string, string> | undefined,
  autoEsc: boolean,
  userName: string,
): string {
  const key = itemKey(kind, label);
  const stored = getAssignedOwner(assignments, key);
  if (!autoEsc || !["", "unassigned", "none", "null"].includes(stored)) return stored;
  const hours = ageHours(createdAt);
  if (hours >= 72) return userName;
  if (hours >= 24) return "Deputy Manager";
  return "unassigned";
}

function ageHours(createdAt?: string): number {
  if (!createdAt) return 0;
  const ms = Date.now() - new Date(createdAt).getTime();
  return Math.max(0, Math.floor(ms / 3600000));
}

function priorityBadge(hours: number): { label: string; color: string } {
  if (hours >= 72) return { label: "P1 Critical", color: "error.main" };
  if (hours >= 24) return { label: "P2 High", color: "warning.main" };
  return { label: "P3 Normal", color: "info.main" };
}

function SectionTitle({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <Box sx={{ mb: 1 }}>
      <Typography variant="subtitle1" fontWeight={700}>{title}</Typography>
      {subtitle && <Typography variant="body2" color="text.secondary">{subtitle}</Typography>}
    </Box>
  );
}

export default function ManagerPage() {
  const qc = useQueryClient();
  const userName = useAuthStore((s) => String((s.user as { full_name?: string })?.full_name || s.role || "Manager"));
  const allowedModules = useAuthStore((s) => s.allowedModules);

  const [rejectReason, setRejectReason] = useState("Policy / budget / risk / missing evidence");
  const [kindFilter, setKindFilter] = useState("all");
  const [priorityFilter, setPriorityFilter] = useState("all");
  const [ownerFilter, setOwnerFilter] = useState("all");
  const [autoEscalate, setAutoEscalate] = useState(true);
  const [handoverNote, setHandoverNote] = useState("");
  const [checklist, setChecklist] = useState<Record<string, boolean>>({});
  const [msg, setMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const { data, refetch } = useQuery({ queryKey: ["manager", "approvals"], queryFn: fetchManagerApprovals });
  const opsQ = useQuery({
    queryKey: ["manager", "ops"],
    queryFn: fetchManagerOps,
    select: (d) => d as OpsStore,
  });
  const lowStockQ = useQuery({ queryKey: ["dashboard", "low-stock"], queryFn: fetchLowStock });
  const oweQ = useQuery({ queryKey: ["accounts", "owe-owed"], queryFn: fetchOweOwedSummary });
  const hrEmpQ = useQuery({ queryKey: ["hr", "employees"], queryFn: () => fetchEmployees("") });

  const ops = opsQ.data;
  const assignments = ops?.assignments ?? {};
  const handoverLog = ops?.handover_log ?? [];
  const decisionLog = ops?.decision_log ?? [];

  const empById = useMemo(() => {
    const map: Record<number, string> = {};
    for (const e of (hrEmpQ.data as Record<string, unknown>[]) ?? []) {
      const id = Number(e.id);
      if (!id) continue;
      map[id] = `${String(e.first_name ?? "")} ${String(e.last_name ?? "")}`.trim() || `Employee #${id}`;
    }
    return map;
  }, [hrEmpQ.data]);

  const invalidate = () => qc.invalidateQueries({ queryKey: ["manager"] });

  const persistOps = async (patch: Partial<OpsStore>) => {
    const current = (opsQ.data ?? {}) as OpsStore;
    await saveManagerOps({ ...current, ...patch });
    qc.invalidateQueries({ queryKey: ["manager", "ops"] });
  };

  const setAssignedOwner = async (key: string, owner: string) => {
    const assigns = { ...assignments, [key]: owner };
    await persistOps({ assignments: assigns });
    setMsg({ type: "success", text: `Assigned to ${owner}.` });
  };

  const logDecision = async (kind: string, label: string, decision: string, reason = "") => {
    const entry = {
      at: new Date().toISOString(),
      by: userName,
      kind,
      label,
      decision,
      reason,
    };
    const current = (opsQ.data ?? {}) as OpsStore;
    const log = [entry, ...(current.decision_log ?? [])].slice(0, 120);
    await persistOps({ decision_log: log });
  };

  const refreshAfterApproval = (kind: string) => {
    invalidate();
    if (kind === "discount") invalidateAfterSale(qc);
    else if (kind === "transfer") invalidateAfterInventory(qc);
    else if (kind === "claim") invalidateAfterClaim(qc);
    else if (kind === "leave") invalidateAfterLeave(qc);
  };

  const handleApprove = async (kind: string, label: string, fn: () => Promise<unknown>) => {
    try {
      await fn();
      await logDecision(kind, label, "approve");
      setMsg({ type: "success", text: "Approved." });
      refreshAfterApproval(kind);
    } catch {
      setMsg({ type: "error", text: "Approval failed." });
    }
  };

  const handleReject = async (kind: string, label: string, fn: () => Promise<unknown>) => {
    const reason = rejectReason.trim();
    if (!reason) {
      setMsg({ type: "error", text: "Rejection reason is required." });
      return;
    }
    try {
      await fn();
      await logDecision(kind, label, "reject", reason);
      setMsg({ type: "success", text: "Rejected." });
      refreshAfterApproval(kind);
    } catch {
      setMsg({ type: "error", text: "Rejection failed." });
    }
  };

  const d = data as Record<string, unknown> & { stats?: Record<string, number> } | undefined;
  const stats = d?.stats ?? {};
  const leaveRows = ((d?.leave_requests as Record<string, unknown>[]) ?? []).filter((r) => r.status === "pending");
  const claimRows = ((d?.claims as Record<string, unknown>[]) ?? []).filter((r) => r.status === "draft");

  const queue = useMemo(() => {
    const items: Array<Record<string, unknown>> = [];
    for (const r of (d?.discount_requests as Record<string, unknown>[]) ?? []) {
      const qty = Number(r.quantity ?? 1);
      const label = `${r.product_name} x${qty}`;
      const kind = "Discount Approval";
      const key = itemKey(kind, label);
      const regular = Number(r.regular_price ?? 0);
      const requested = Number(r.requested_price ?? 0);
      const pct = Number(r.discount_percentage ?? 0);
      const reqName = empById[Number(r.requested_by)] ?? `User #${r.requested_by}`;
      const owner = resolveOwner(kind, label, r.created_at as string, assignments, autoEscalate, userName);
      items.push({
        ...r,
        queue_type: "discount",
        type_key: "discount",
        kind,
        item_key: key,
        owner,
        headline: `Sales price exception — ${r.product_name}`,
        detail_lines: [
          `Qty ${qty}: list ${formatMoney(regular)} → requested ${formatMoney(requested)} (${pct.toFixed(1)}% off).`,
          `Asked by ${reqName}. If you approve, a sale is recorded at the discounted price (stock must cover the quantity).`,
        ],
        label,
        created_at: r.created_at,
      });
    }
    for (const r of (d?.incoming_transfers as Record<string, unknown>[]) ?? []) {
      const label = `From ${r.from_name || "N/A"} | ${r.summary || "N/A"}`;
      const kind = "Inventory Transfer";
      const key = itemKey(kind, label);
      const note = String(r.note || "").trim();
      const detailLines = [
        `Lines: ${r.summary || "—"}`,
        "Approve: receive stock into this workspace. Reject: decline so the sender keeps their stock.",
      ];
      if (note) detailLines.splice(1, 0, `Their note: ${note}`);
      items.push({
        ...r,
        queue_type: "transfer",
        type_key: "transfer",
        kind,
        item_key: key,
        owner: resolveOwner(kind, label, r.created_at as string, assignments, autoEscalate, userName),
        headline: `Incoming stock transfer — from ${r.from_name || "Another workspace"}`,
        detail_lines: detailLines,
        label,
        created_at: r.created_at,
      });
    }
    for (const r of claimRows) {
      const label = `${r.title} | ${formatMoney(Number(r.amount ?? 0))}`;
      const kind = "Expense Claim";
      const key = itemKey(kind, label);
      const en = empById[Number(r.employee_id)] ?? `Employee #${r.employee_id}`;
      const detailLines = [
        `${formatMoney(Number(r.amount ?? 0))} · category ${r.category} · date ${r.date} · by ${en}`,
        "Approve: marks the claim approved for finance / payroll follow-up.",
      ];
      const rn = String(r.receipt_note || "").trim();
      if (rn) detailLines.splice(1, 0, `Receipt / note: ${rn.length > 160 ? `${rn.slice(0, 160)}…` : rn}`);
      items.push({
        ...r,
        queue_type: "claim",
        type_key: "claim",
        kind,
        item_key: key,
        owner: resolveOwner(kind, label, r.created_at as string, assignments, autoEscalate, userName),
        headline: `Expense claim — ${r.title}`,
        detail_lines: detailLines,
        label,
        created_at: r.created_at,
      });
    }
    for (const r of leaveRows) {
      const label = `Employee #${r.employee_id} | ${r.start_date} to ${r.end_date}`;
      const kind = "Leave Request";
      const key = itemKey(kind, label);
      const en = empById[Number(r.employee_id)] ?? `Employee #${r.employee_id}`;
      const detailLines = [
        `${en}: ${r.start_date} → ${r.end_date} (${Number(r.days ?? 0)} day(s)).`,
        "Approve or reject the time away request for this employee.",
      ];
      const rs = String(r.reason || "").trim();
      if (rs) detailLines.splice(1, 0, `Reason: ${rs.length > 200 ? `${rs.slice(0, 200)}…` : rs}`);
      items.push({
        ...r,
        queue_type: "leave",
        type_key: "leave",
        kind,
        item_key: key,
        owner: resolveOwner(kind, label, r.created_at as string, assignments, autoEscalate, userName),
        headline: `Leave request — Employee #${r.employee_id}`,
        detail_lines: detailLines,
        label,
        created_at: r.created_at,
      });
    }
    return items.sort((a, b) => String(a.created_at || "").localeCompare(String(b.created_at || "")));
  }, [d, claimRows, leaveRows, assignments, autoEscalate, userName, empById]);

  const autoEscalated = useMemo(() => {
    if (!autoEscalate) return 0;
    let n = 0;
    for (const item of queue) {
      const key = String(item.item_key);
      const stored = getAssignedOwner(assignments, key);
      const resolved = String(item.owner);
      if (["", "unassigned", "none", "null"].includes(stored) && resolved !== "unassigned") n += 1;
    }
    return n;
  }, [queue, assignments, autoEscalate]);

  const filteredQueue = useMemo(() => {
    return queue.filter((item) => {
      if (kindFilter !== "all" && item.type_key !== kindFilter) return false;
      const hours = ageHours(item.created_at as string);
      const pri = priorityBadge(hours).label;
      if (priorityFilter === "p1" && !pri.startsWith("P1")) return false;
      if (priorityFilter === "p2" && !pri.startsWith("P2")) return false;
      if (priorityFilter === "p3" && !pri.startsWith("P3")) return false;
      const owner = String(item.owner || "unassigned");
      if (ownerFilter === "mine" && owner !== userName) return false;
      if (ownerFilter === "unassigned" && owner !== "unassigned") return false;
      return true;
    }).slice(0, 18);
  }, [queue, kindFilter, priorityFilter, ownerFilter, userName]);

  const lowStock = (lowStockQ.data as Array<{ name?: string; stock?: number; min_stock?: number }>) ?? [];
  const owe = oweQ.data as {
    receivables?: Array<{ invoice_number?: string; customer_name?: string; due_date?: string }>;
    overdue_ar?: number;
  } | undefined;
  const overdueInvoices = (owe?.receivables ?? []).filter((r) => {
    if (!r.due_date) return false;
    return new Date(r.due_date) < new Date();
  });

  const sla24 = queue.filter((q) => ageHours(q.created_at as string) >= 24).length;
  const sla72 = queue.filter((q) => ageHours(q.created_at as string) >= 72).length;
  const commercialRisk = overdueInvoices.length + lowStock.length;
  const peopleBack = leaveRows.length + claimRows.length;

  const saveChecklist = async () => {
    const saved = { ...((opsQ.data?.checklist as Record<string, boolean>) ?? {}), ...checklist };
    await persistOps({ checklist: saved });
    setMsg({ type: "success", text: "Checklist saved." });
  };

  const signHandover = async (stage: string) => {
    const note = handoverNote.trim() || (stage.includes("Incoming") ? "Incoming shift acknowledged." : "");
    if (stage.includes("Outgoing") && !note) {
      setMsg({ type: "error", text: "Add a handover note before outgoing sign-off." });
      return;
    }
    const entry = { at: new Date().toISOString(), by: userName, stage, note };
    const log = [entry, ...handoverLog].slice(0, 120);
    await persistOps({ handover_log: log });
    setHandoverNote("");
    setMsg({ type: "success", text: stage.includes("Outgoing") ? "Outgoing handover signed." : "Incoming handover acknowledged." });
  };

  const quickLinks = [
    allowedModules.includes("crm") && { label: "CRM — Pipeline", to: "/app/crm?tab=pipeline" },
    allowedModules.includes("crm") && { label: "CRM — Overview", to: "/app/crm?tab=overview" },
    allowedModules.includes("accounts") && { label: "Accounts — Reports", to: "/app/accounts" },
  ].filter(Boolean) as { label: string; to: string }[];

  return (
    <div>
      <PageHeader title="Manager Operations Center" subtitle="Approve work items, watch risk, complete handover." />

      {quickLinks.length > 0 && (
        <Stack direction="row" spacing={1} sx={{ mb: 2, flexWrap: "wrap" }}>
          {quickLinks.map((l) => (
            <Button key={l.label} component={RouterLink} to={l.to} variant="outlined" size="small">{l.label}</Button>
          ))}
        </Stack>
      )}

      <Divider sx={{ my: 2 }} />

      {/* Flet manager_view embeds build_settings(..., report_only=True) — same business engine */}
      <SectionTitle title="Business Reports" subtitle="Executive, operations, finance, inventory, HR, and document register." />
      <Box sx={{ mb: 3 }}>
        <ReportsPage embedded />
      </Box>

      <Divider sx={{ my: 2 }} />

      <SectionTitle
        title="Pending approvals"
        subtitle="Reject needs a reason in the box below. Approve / Reject buttons are on the right of each row."
      />
      <FormControlLabel
        control={<Checkbox checked={autoEscalate} onChange={(e) => setAutoEscalate(e.target.checked)} />}
        label="Auto-escalate by SLA (24h → Deputy, 72h → Manager)"
        sx={{ mb: 1 }}
      />
      <Stack direction="row" spacing={2} sx={{ mb: 2 }} flexWrap="wrap">
        <TextField select size="small" label="Type" value={kindFilter} onChange={(e) => setKindFilter(e.target.value)} sx={{ minWidth: 120 }}>
          <MenuItem value="all">All types</MenuItem>
          <MenuItem value="discount">Sales</MenuItem>
          <MenuItem value="transfer">Stock</MenuItem>
          <MenuItem value="claim">Expense</MenuItem>
          <MenuItem value="leave">Leave</MenuItem>
        </TextField>
        <TextField select size="small" label="Priority" value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)} sx={{ minWidth: 120 }}>
          <MenuItem value="all">All priorities</MenuItem>
          <MenuItem value="p1">P1 Critical</MenuItem>
          <MenuItem value="p2">P2 High</MenuItem>
          <MenuItem value="p3">P3 Normal</MenuItem>
        </TextField>
        <TextField select size="small" label="Owner" value={ownerFilter} onChange={(e) => setOwnerFilter(e.target.value)} sx={{ minWidth: 140 }}>
          <MenuItem value="all">All owners</MenuItem>
          <MenuItem value="mine">Assigned to me</MenuItem>
          <MenuItem value="unassigned">Unassigned</MenuItem>
        </TextField>
        <Button size="small" onClick={() => { setKindFilter("all"); setPriorityFilter("all"); setOwnerFilter("all"); }}>Clear filters</Button>
      </Stack>
      <TextField
        label="Rejection reason (required for Reject)"
        value={rejectReason}
        onChange={(e) => setRejectReason(e.target.value)}
        fullWidth
        size="small"
        sx={{ mb: 2 }}
      />
      <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 2 }}>
        Showing {filteredQueue.length} of {queue.length} task(s).
        {autoEscalated > 0 && ` · ${autoEscalated} auto-escalated by SLA.`}
      </Typography>

      <Stack spacing={2} sx={{ mb: 2 }}>
        {filteredQueue.map((item) => {
          const hours = ageHours(item.created_at as string);
          const pri = priorityBadge(hours);
          const detailLines = (item.detail_lines as string[]) ?? [String(item.detail || "")];
          const owner = String(item.owner || "unassigned");
          const iKey = String(item.item_key);
          return (
            <Card key={`${item.queue_type}-${item.id}`} variant="outlined">
              <CardContent>
                <Stack direction={{ xs: "column", md: "row" }} spacing={2} justifyContent="space-between">
                  <Box flex={1}>
                    <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" sx={{ mb: 1 }}>
                      <Typography variant="caption" sx={{ bgcolor: "action.selected", px: 1, borderRadius: 1 }}>{String(item.kind)}</Typography>
                      <Typography variant="caption" color={pri.color} fontWeight={700}>{pri.label}</Typography>
                      <Typography variant="subtitle2" fontWeight={700}>{String(item.headline)}</Typography>
                    </Stack>
                    {detailLines.filter(Boolean).map((line, i) => (
                      <Typography key={i} variant="body2">{line}</Typography>
                    ))}
                    <Typography variant="caption" color="text.secondary">
                      Open {hours}h · created {String(item.created_at || "N/A").slice(0, 16).replace("T", " ")} · routing: {owner}
                    </Typography>
                  </Box>
                  <Stack spacing={1} sx={{ minWidth: 200 }}>
                    <Button
                      variant="contained"
                      color="success"
                      onClick={() => {
                        const kind = String(item.kind);
                        const label = String(item.label);
                        const id = Number(item.id);
                        if (item.type_key === "discount") handleApprove(kind, label, () => approveDiscount(id));
                        else if (item.type_key === "transfer") handleApprove(kind, label, () => approveTransfer(id));
                        else if (item.type_key === "claim") handleApprove(kind, label, () => approveClaim(id));
                        else handleApprove(kind, label, () => approveLeave(id));
                      }}
                    >
                      Approve
                    </Button>
                    <Button
                      variant="outlined"
                      color="error"
                      onClick={() => {
                        const kind = String(item.kind);
                        const label = String(item.label);
                        const id = Number(item.id);
                        if (item.type_key === "discount") handleReject(kind, label, () => rejectDiscount(id));
                        else if (item.type_key === "transfer") handleReject(kind, label, () => rejectTransfer(id));
                        else if (item.type_key === "claim") handleReject(kind, label, () => rejectClaim(id));
                        else handleReject(kind, label, () => rejectLeave(id));
                      }}
                    >
                      Reject
                    </Button>
                    <Stack direction="row" spacing={0.5} flexWrap="wrap" justifyContent="center">
                      <Button size="small" onClick={() => setAssignedOwner(iKey, userName)}>Assign me</Button>
                      <Button size="small" onClick={() => setAssignedOwner(iKey, "Deputy Manager")}>Deputy</Button>
                      <Button size="small" onClick={() => setAssignedOwner(iKey, "unassigned")}>Unassign</Button>
                    </Stack>
                  </Stack>
                </Stack>
              </CardContent>
            </Card>
          );
        })}
        {!filteredQueue.length && (
          <Typography color="text.secondary">
            {queue.length ? "No tasks match your filters." : "Nothing is waiting for approval."}
          </Typography>
        )}
      </Stack>

      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 2 }}>
        <Button variant="outlined" onClick={() => refetch()}>Refresh</Button>
        {msg && <Alert severity={msg.type} sx={{ flex: 1 }} onClose={() => setMsg(null)}>{msg.text}</Alert>}
      </Stack>

      <Divider sx={{ my: 2 }} />

      <KpiGrid items={[
        { label: "Inbox", value: String(stats.total_pending ?? queue.length), color: "primary.main" },
        { label: "SLA", value: String(sla24 + sla72), color: sla72 ? "error.main" : sla24 ? "warning.main" : "success.main" },
        { label: "Revenue & stock", value: String(commercialRisk), color: commercialRisk ? "warning.main" : "success.main" },
        { label: "HR", value: String(peopleBack), color: peopleBack ? "warning.main" : "success.main" },
      ]} />

      <Divider sx={{ my: 2 }} />

      <SectionTitle title="Operational risk" subtitle="Inventory, receivables, and HR watch lists." />
      <Grid container spacing={2} sx={{ mb: 3 }}>
        <Grid item xs={12} md={4}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 1 }}>Inventory risk</Typography>
              <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>Low or zero stock</Typography>
              {lowStock.slice(0, 10).map((p) => (
                <Typography key={String(p.name)} variant="body2" sx={{ mb: 0.5 }}>
                  {p.name} | {Number(p.stock) <= 0 ? "Severe" : "Watch"} | on hand {p.stock} | min {p.min_stock}
                </Typography>
              ))}
              {!lowStock.length && <Typography variant="body2" color="text.secondary">Stock levels are healthy.</Typography>}
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} md={4}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 1 }}>Receivables risk</Typography>
              <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>Overdue invoices</Typography>
              {overdueInvoices.slice(0, 10).map((r, i) => {
                const days = r.due_date ? Math.max(0, Math.floor((Date.now() - new Date(String(r.due_date)).getTime()) / 86400000)) : 0;
                return (
                  <Typography key={i} variant="body2" sx={{ mb: 0.5 }}>
                    {r.invoice_number} | {days}d overdue | {r.customer_name}
                  </Typography>
                );
              })}
              {!overdueInvoices.length && <Typography variant="body2" color="text.secondary">No overdue invoices.</Typography>}
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} md={4}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 1 }}>Workforce watch</Typography>
              <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>Pending leave & claims</Typography>
              {leaveRows.slice(0, 6).map((r) => (
                <Typography key={String(r.id)} variant="body2" sx={{ mb: 0.5 }}>
                  Leave pending | Employee #{String(r.employee_id)} | {priorityBadge(ageHours(r.created_at as string)).label}
                </Typography>
              ))}
              {claimRows.slice(0, 6).map((r) => (
                <Typography key={String(r.id)} variant="body2" sx={{ mb: 0.5 }}>
                  Claim pending | {String(r.title)} | {formatMoney(Number(r.amount ?? 0))}
                </Typography>
              ))}
              {!leaveRows.length && !claimRows.length && (
                <Typography variant="body2" color="text.secondary">No staffing escalations.</Typography>
              )}
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      <Divider sx={{ my: 2 }} />

      <SectionTitle title="Shift handover" subtitle="Checklist, sign-off, and notes for the next shift." />
      <Stack spacing={1} sx={{ mb: 2 }}>
        {CHECKLIST_LABELS.map((label) => (
          <FormControlLabel
            key={label}
            control={
              <Checkbox
                checked={checklist[label] ?? ops?.checklist?.[label] ?? false}
                onChange={(e) => setChecklist({ ...checklist, [label]: e.target.checked })}
              />
            }
            label={label}
          />
        ))}
      </Stack>
      <Stack direction="row" spacing={1} sx={{ mb: 2 }} flexWrap="wrap">
        <Button variant="contained" onClick={saveChecklist}>Save Checklist</Button>
        <Button variant="contained" color="warning" onClick={() => signHandover("Outgoing sign-off")}>Sign-off Outgoing</Button>
        <Button variant="contained" color="success" onClick={() => signHandover("Incoming acknowledgment")}>Acknowledge Incoming</Button>
      </Stack>
      <TextField
        label="Shift handover note"
        placeholder="Outstanding issues, risks, and next-shift priorities"
        value={handoverNote}
        onChange={(e) => setHandoverNote(e.target.value)}
        multiline
        minRows={2}
        fullWidth
        sx={{ mb: 2 }}
      />
      <Stack spacing={0.5} sx={{ mb: 3 }}>
        {handoverLog.slice(0, 12).map((r, i) => (
          <Typography key={i} variant="body2">
            {String(r.at || "").slice(0, 16).replace("T", " ")} | {r.stage} | {r.by} | {r.note}
          </Typography>
        ))}
        {!handoverLog.length && <Typography variant="body2" color="text.secondary">No handover records yet.</Typography>}
      </Stack>

      <Divider sx={{ my: 2 }} />

      <SectionTitle title="Decision audit log" subtitle="Recent approve / reject actions." />
      <Stack spacing={0.5}>
        {decisionLog.slice(0, 15).map((r, i) => (
          <Box key={i}>
            <Typography variant="body2">
              {String(r.at || "").slice(0, 16).replace("T", " ")} | {String(r.decision || "").toUpperCase()} | {r.kind} | {r.label} | {r.by}
            </Typography>
            {r.reason && <Typography variant="caption" color="text.secondary">Reason: {r.reason}</Typography>}
          </Box>
        ))}
        {!decisionLog.length && <Typography variant="body2" color="text.secondary">No decision logs yet.</Typography>}
      </Stack>
    </div>
  );
}
