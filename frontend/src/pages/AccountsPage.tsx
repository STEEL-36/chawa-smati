import { useEffect, useMemo, useState } from "react";
import {
  Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, Divider,
  Grid, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import SectionTabs from "@/components/SectionTabs";
import DataTable from "@/components/DataTable";
import FileUpload from "@/components/FileUpload";
import { KpiGrid } from "@/components/KpiCard";
import SpeedometerCard from "@/components/accounts/SpeedometerCard";
import AgingBars from "@/components/accounts/AgingBars";
import {
  approveAccountsClaim, createAccount, createAsset, createBankAccount, createBankTransaction, createBill, createBudget,
  deleteAccountDocument, deleteBudget, deleteDeptPreset, downloadAccountDocument, exportDeptReport, fetchAccountDocuments,
  fetchAccountsClaims, fetchAccountsStaffDirectory, fetchAssets, fetchBalanceSheet, fetchBankAccounts, fetchBankTransactions, fetchBills, fetchBudgets,
  fetchChartOfAccounts, fetchDeptPresets, fetchDeptReportPreview, fetchJournals, fetchOweOwedSummary,
  fetchAccountsExpenseLimits, fetchProfitLoss, payBill, postJournal, reconcileTransaction,
  registerAccountDocument, rejectAccountsClaim, saveDeptPreset, setAccountsExpenseLimit, deleteAccountsExpenseLimit,
} from "@/services/accounts";
import { fetchDepartments, fetchEmployees } from "@/services/hr";
import { apiErrorMessage, formatMoney } from "@/utils/format";
import { useAuthStore } from "@/store/authStore";
import { useDashboardSummary } from "@/services/dashboard";
import { invalidateAfterAccountsLedger, invalidateAfterClaim } from "@/utils/queryInvalidation";

const ACCOUNT_TYPES = ["asset", "liability", "equity", "revenue", "expense"];
const AGENDAS = ["Bank Slips", "Bank Statements", "Invoices", "Receipts", "Tax", "Payroll", "Contracts", "Audit", "Other"];
const ROLES = [
  "admin", "manager", "accountant", "sales", "inventory", "hr",
  "restaurant_cashier", "restaurant_waiter", "restaurant_kitchen",
];
const EXPENSE_CATEGORIES = ["Rent", "Utilities", "Salaries", "Supplies", "Marketing", "Transport", "Maintenance", "Other"];
const VIEW_PRESETS = [
  { id: "graph_details", label: "Analyst: Graphs + Details" },
  { id: "details_graph", label: "Audit: Details + Charts" },
  { id: "dashboard_details", label: "Manager: Speedometer Dashboard + Details" },
  { id: "dashboard_only", label: "Executive: Speedometer Dashboard" },
];
const DEPT_CATEGORIES = ["overview", "expenses", "invoices", "bills", "budgets"];
const DEPT_RANGES = ["today", "7d", "30d", "all"];
const DEPT_FORMATS = ["excel", "word", "ppt", "csv", "json"];
const RANGE_LABELS: Record<string, string> = {
  today: "Today", "7d": "Last 7 days", "30d": "Last 30 days", all: "All time",
};

export default function AccountsPage() {
  const qc = useQueryClient();
  const role = String(useAuthStore((s) => s.role) || "").toLowerCase();
  const isAdmin = role === "admin";
  const userId = Number(useAuthStore((s) => (s.user as { id?: number } | null)?.id) || 0);
  const [deptScopeReady, setDeptScopeReady] = useState(isAdmin);
  const summaryQ = useDashboardSummary();
  const predictor = ((summaryQ.data as Record<string, unknown> | undefined)?.required_profit_predictor ?? null) as Record<string, unknown> | null;
  const [predExpenses, setPredExpenses] = useState("");
  const [predBuffer, setPredBuffer] = useState("10");
  const [dlg, setDlg] = useState<"" | "bank" | "tx" | "budget" | "doc" | "asset">("");
  const [selectedBank, setSelectedBank] = useState<number | null>(null);
  const [pendingUpload, setPendingUpload] = useState<{ id: number; token: string } | null>(null);

  const [accountForm, setAccountForm] = useState({ code: "", name: "", account_type: "asset", currency: "TZS" });
  const [journalMeta, setJournalMeta] = useState({ reference: "", date: new Date().toISOString().slice(0, 10), description: "" });
  const [journalLines, setJournalLines] = useState([{ account_id: "", debit: "", credit: "" }]);
  const [billForm, setBillForm] = useState({ bill_number: "", vendor_name: "", amount: "", due_date: "" });
  const [bankForm, setBankForm] = useState({ name: "", bank_name: "", account_no: "", currency: "TZS", balance: 0 });
  const [txForm, setTxForm] = useState({ date: new Date().toISOString().slice(0, 10), description: "", amount: "", tx_type: "credit" as "credit" | "debit" });
  const [budgetForm, setBudgetForm] = useState({ name: "", amount: "", period: "monthly", start_date: "", end_date: "", category: "" });
  const [docForm, setDocForm] = useState({ title: "", agenda: "Other", notes: "" });
  const [assetForm, setAssetForm] = useState({
    name: "", asset_type: "equipment", purchase_date: new Date().toISOString().slice(0, 10),
    purchase_price: 0, salvage_value: 0, useful_life_years: 5,
  });
  const [limitForm, setLimitForm] = useState({
    role: "sales", user_id: "", category: "all", daily: 0, monthly: 0, yearly: 0,
  });
  const [viewPreset, setViewPreset] = useState("graph_details");
  const [accountsTab, setAccountsTab] = useState("chart");
  const [chartMsg, setChartMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [acctMsg, setAcctMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [deptForm, setDeptForm] = useState({
    category: "overview", range: "30d", format: "excel", dept: "", presetName: "", presetId: "",
  });

  const inv = (key: string) => qc.invalidateQueries({ queryKey: ["accounts", key] });
  const onAcctErr = (err: unknown) => setAcctMsg({ type: "error", text: apiErrorMessage(err) });
  const onAcctOk = (text: string) => setAcctMsg({ type: "success", text });
  const analyticalTab = accountsTab === "chart" || accountsTab === "reports";
  const showDashboard = analyticalTab && viewPreset.includes("dashboard");
  const showGraph = analyticalTab && viewPreset.includes("graph");

  const chartQ = useQuery({ queryKey: ["accounts", "chart"], queryFn: fetchChartOfAccounts });
  const jeQ = useQuery({ queryKey: ["accounts", "journals"], queryFn: fetchJournals });
  const plQ = useQuery({ queryKey: ["accounts", "pl"], queryFn: fetchProfitLoss });
  const bsQ = useQuery({ queryKey: ["accounts", "bs"], queryFn: fetchBalanceSheet });
  const billsQ = useQuery({ queryKey: ["accounts", "bills"], queryFn: fetchBills });
  const bankQ = useQuery({ queryKey: ["accounts", "bank"], queryFn: fetchBankAccounts });
  const txQ = useQuery({
    queryKey: ["accounts", "tx", selectedBank],
    queryFn: () => fetchBankTransactions(selectedBank!),
    enabled: selectedBank != null,
  });
  const budgetQ = useQuery({ queryKey: ["accounts", "budgets"], queryFn: fetchBudgets });
  const docsQ = useQuery({ queryKey: ["accounts", "docs"], queryFn: () => fetchAccountDocuments() });
  const assetsQ = useQuery({ queryKey: ["accounts", "assets"], queryFn: fetchAssets });
  const oweQ = useQuery({ queryKey: ["accounts", "owe-owed"], queryFn: fetchOweOwedSummary });
  const limitsQ = useQuery({ queryKey: ["accounts", "limits"], queryFn: fetchAccountsExpenseLimits });
  const usersQ = useQuery({ queryKey: ["accounts", "staff-directory"], queryFn: fetchAccountsStaffDirectory });
  const claimsQ = useQuery({ queryKey: ["accounts", "claims"], queryFn: () => fetchAccountsClaims("draft") });
  const hrEmpQ = useQuery({
    queryKey: ["hr", "employees", "all"],
    queryFn: () => fetchEmployees(""),
    enabled: !isAdmin,
  });
  const deptPreviewQ = useQuery({
    queryKey: ["accounts", "dept-preview", deptForm.category, deptForm.range, deptForm.dept, deptScopeReady],
    queryFn: () => fetchDeptReportPreview({
      category: deptForm.category,
      range: deptForm.range,
      // Server resolve_dept_scope locks non-admin; pass numeric dept only when set
      dept: /^\d+$/.test(deptForm.dept) ? Number(deptForm.dept) : undefined,
    }),
    enabled: deptScopeReady,
  });
  const deptPresetsQ = useQuery({ queryKey: ["accounts", "dept-presets"], queryFn: fetchDeptPresets });
  const hrDeptsQ = useQuery({ queryKey: ["hr", "departments"], queryFn: fetchDepartments });

  // Flet DIFF-ACC-03: non-admin locked to own department / unassigned (no "All")
  useEffect(() => {
    if (isAdmin) {
      setDeptScopeReady(true);
      return;
    }
    const emps = (hrEmpQ.data as Record<string, unknown>[] | undefined);
    if (!emps) return;
    const mine = emps.find((e) => Number((e as { user_id?: number }).user_id) === userId);
    const did = mine?.department_id != null ? String(mine.department_id) : "unassigned";
    setDeptForm((prev) => (prev.dept === did ? prev : { ...prev, dept: did }));
    setDeptScopeReady(true);
  }, [isAdmin, hrEmpQ.data, userId]);

  const accountMut = useMutation({
    mutationFn: () => createAccount(accountForm),
    onSuccess: () => {
      inv("chart");
      setAccountForm({ code: "", name: "", account_type: "asset", currency: "TZS" });
      setChartMsg({ type: "success", text: `Account '${accountForm.name}' added.` });
    },
    onError: () => setChartMsg({ type: "error", text: "Code, name and type required." }),
  });
  const journalMut = useMutation({
    mutationFn: () => postJournal({
      reference: journalMeta.reference,
      date: journalMeta.date,
      description: journalMeta.description,
      lines: journalLines
        .filter((l) => l.account_id)
        .map((l) => ({
          account_id: Number(l.account_id),
          debit: Number(l.debit || 0),
          credit: Number(l.credit || 0),
        })),
    }),
    onSuccess: () => {
      invalidateAfterAccountsLedger(qc);
      setDlg("");
      setJournalMeta({ reference: "", date: new Date().toISOString().slice(0, 10), description: "" });
      setJournalLines([{ account_id: "", debit: "", credit: "" }]);
      onAcctOk("Journal posted.");
    },
    onError: onAcctErr,
  });
  const billMut = useMutation({
    mutationFn: () => createBill({ ...billForm, amount: Number(billForm.amount), due_date: billForm.due_date || undefined }),
    onSuccess: () => { inv("bills"); setDlg(""); onAcctOk("Bill saved."); },
    onError: onAcctErr,
  });
  const payMut = useMutation({
    mutationFn: payBill,
    onSuccess: () => { invalidateAfterAccountsLedger(qc); onAcctOk("Bill paid."); },
    onError: onAcctErr,
  });
  const bankMut = useMutation({
    mutationFn: () => createBankAccount(bankForm),
    onSuccess: () => { inv("bank"); setDlg(""); onAcctOk("Bank account created."); },
    onError: onAcctErr,
  });
  const txMut = useMutation({
    mutationFn: () => createBankTransaction(selectedBank!, { ...txForm, amount: Number(txForm.amount) }),
    onSuccess: () => { inv("tx"); inv("bank"); setDlg(""); onAcctOk("Transaction saved."); },
    onError: onAcctErr,
  });
  const budgetMut = useMutation({
    mutationFn: () => createBudget({ ...budgetForm, amount: Number(budgetForm.amount) }),
    onSuccess: () => { inv("budgets"); setDlg(""); onAcctOk("Budget saved."); },
    onError: onAcctErr,
  });
  const delBudgetMut = useMutation({
    mutationFn: deleteBudget,
    onSuccess: () => { inv("budgets"); onAcctOk("Budget deleted."); },
    onError: onAcctErr,
  });
  const docMut = useMutation({
    mutationFn: () => registerAccountDocument({ session_id: pendingUpload!.id, token: pendingUpload!.token, ...docForm }),
    onSuccess: () => { inv("docs"); setDlg(""); setPendingUpload(null); onAcctOk("Document registered."); },
    onError: onAcctErr,
  });
  const delDocMut = useMutation({
    mutationFn: deleteAccountDocument,
    onSuccess: () => { inv("docs"); onAcctOk("Document deleted."); },
    onError: onAcctErr,
  });
  const assetMut = useMutation({
    mutationFn: () => createAsset({ ...assetForm, purchase_price: Number(assetForm.purchase_price) }),
    onSuccess: () => { inv("assets"); setDlg(""); onAcctOk("Asset added."); },
    onError: onAcctErr,
  });
  const reconMut = useMutation({
    mutationFn: reconcileTransaction,
    onSuccess: () => { inv("tx"); onAcctOk("Reconciled."); },
    onError: onAcctErr,
  });
  const limitMut = useMutation({
    mutationFn: () => setAccountsExpenseLimit({
      ...limitForm,
      user_id: limitForm.user_id ? Number(limitForm.user_id) : undefined,
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["accounts", "limits"] }); onAcctOk("Limit saved."); },
    onError: onAcctErr,
  });
  const delLimitMut = useMutation({
    mutationFn: deleteAccountsExpenseLimit,
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["accounts", "limits"] }); onAcctOk("Limit deleted."); },
    onError: onAcctErr,
  });
  const approveClaimMut = useMutation({
    mutationFn: approveAccountsClaim,
    onSuccess: () => { invalidateAfterClaim(qc); onAcctOk("Claim approved."); },
    onError: onAcctErr,
  });
  const rejectClaimMut = useMutation({
    mutationFn: rejectAccountsClaim,
    onSuccess: () => { invalidateAfterClaim(qc); onAcctOk("Claim rejected."); },
    onError: onAcctErr,
  });

  const pl = plQ.data as Record<string, number> | undefined;
  const owe = oweQ.data;
  const chartAccounts = (chartQ.data as Record<string, unknown>[]) ?? [];
  const groupedAccounts = useMemo(() => {
    return ACCOUNT_TYPES.map((type) => ({
      type,
      items: chartAccounts.filter((a) => String(a.account_type || a.type) === type),
    })).filter((g) => g.items.length > 0);
  }, [chartAccounts]);
  const claimRows = ((claimsQ.data as Record<string, unknown>[]) ?? [])
    .filter((r) => String(r.status ?? "").toLowerCase() === "draft");

  const speedoBase = Math.max(
    Math.abs(Number(pl?.revenue ?? pl?.total_revenue ?? 0)),
    Math.abs(Number(pl?.expenses ?? 0)),
    Math.abs(Number(pl?.net_income ?? pl?.net ?? 0)),
    Math.abs(Number((bsQ.data as Record<string, number>)?.assets ?? 0)),
    1,
  );

  const speedoRow = (
    <Grid container spacing={2} sx={{ mb: 2 }}>
      <Grid item xs={6} md={3}><SpeedometerCard label="Revenue" value={Number(pl?.revenue ?? pl?.total_revenue ?? 0)} color="#2e7d32" format={formatMoney} base={speedoBase} /></Grid>
      <Grid item xs={6} md={3}><SpeedometerCard label="Expenses" value={Number(pl?.expenses ?? 0)} color="#d32f2f" format={formatMoney} base={speedoBase} /></Grid>
      <Grid item xs={6} md={3}><SpeedometerCard label="Net income" value={Number(pl?.net_income ?? pl?.net ?? 0)} color="#1565c0" format={formatMoney} base={speedoBase} /></Grid>
      <Grid item xs={6} md={3}><SpeedometerCard label="Assets" value={Number((bsQ.data as Record<string, number>)?.assets ?? 0)} color="#6a1b9a" format={formatMoney} base={speedoBase} /></Grid>
    </Grid>
  );

  const applyDeptPreset = () => {
    const presets = (deptPresetsQ.data as Record<string, unknown>[]) ?? [];
    const row = presets.find((p) => String(p.id) === deptForm.presetId);
    if (!row) return;
    setDeptForm({
      ...deptForm,
      category: String(row.category ?? "overview"),
      range: String(row.range ?? "30d"),
      format: String(row.format ?? "excel"),
      dept: row.dept != null ? String(row.dept) : "",
      presetName: String(row.name ?? ""),
    });
  };

  const exportDept = async () => {
    const blob = await exportDeptReport({
      category: deptForm.category,
      range: deptForm.range,
      format: deptForm.format,
      dept: /^\d+$/.test(deptForm.dept) ? Number(deptForm.dept) : undefined,
    });
    const ext = deptForm.format === "word" ? "docx" : deptForm.format === "ppt" ? "pptx" : deptForm.format === "excel" ? "xlsx" : deptForm.format;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `dept-report.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div>
      <PageHeader title="Accounts" />
      {acctMsg && (
        <Alert severity={acctMsg.type} sx={{ mb: 2 }} onClose={() => setAcctMsg(null)}>{acctMsg.text}</Alert>
      )}
      {chartMsg && (
        <Alert severity={chartMsg.type} sx={{ mb: 2 }} onClose={() => setChartMsg(null)}>{chartMsg.text}</Alert>
      )}
      {(accountsTab === "chart" || accountsTab === "reports") && (
        <Stack direction="row" spacing={2} sx={{ mb: 2 }} alignItems="center">
          <TextField select size="small" label="Accounts View Preset" value={viewPreset} onChange={(e) => setViewPreset(e.target.value)} sx={{ minWidth: 340 }}>
            {VIEW_PRESETS.map((p) => <MenuItem key={p.id} value={p.id}>{p.label}</MenuItem>)}
          </TextField>
        </Stack>
      )}
      {showDashboard && speedoRow}
      {showGraph && (
        <Grid container spacing={2} sx={{ mb: 2 }}>
          <Grid item xs={12} md={6}>
            <AgingBars
              title="P&L breakdown"
              data={Object.fromEntries(
                Object.entries(pl ?? {})
                  .filter(([k]) => !["net", "net_income", "total_revenue"].includes(k))
                  .slice(0, 6)
                  .map(([k, v]) => [k, Number(v)]),
              )}
              color="#1565c0"
            />
          </Grid>
        </Grid>
      )}

      <SectionTabs tabs={[
        {
          id: "chart",
          label: "Chart of Accounts",
          content: (
            <>
              <Grid container spacing={2} sx={{ mb: 2 }}>
                <Grid item xs={12} md={4}>
                  <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
                    <Typography variant="caption" color="text.secondary">We Owe (Payables)</Typography>
                    <Typography variant="h5" color="error.main" fontWeight={700}>{formatMoney(owe?.payables_total ?? 0)}</Typography>
                  </Box>
                </Grid>
                <Grid item xs={12} md={4}>
                  <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
                    <Typography variant="caption" color="text.secondary">Owed To Us (Receivables)</Typography>
                    <Typography variant="h5" color="success.main" fontWeight={700}>{formatMoney(owe?.receivables_total ?? 0)}</Typography>
                  </Box>
                </Grid>
                <Grid item xs={12} md={4}>
                  <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
                    <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>Details</Typography>
                    <Button variant="contained" size="small" onClick={() => setAccountsTab("owe_owed")}>Open</Button>
                  </Box>
                </Grid>
              </Grid>

              <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 1 }}>Add Account</Typography>
              <Stack direction="row" spacing={2} flexWrap="wrap" sx={{ mb: 1 }}>
                <TextField label="Code" size="small" value={accountForm.code} onChange={(e) => setAccountForm({ ...accountForm, code: e.target.value })} sx={{ width: 120 }} />
                <TextField label="Account Name" size="small" value={accountForm.name} onChange={(e) => setAccountForm({ ...accountForm, name: e.target.value })} sx={{ minWidth: 180, flex: 1 }} />
                <TextField select label="Type" size="small" value={accountForm.account_type} onChange={(e) => setAccountForm({ ...accountForm, account_type: e.target.value })} sx={{ width: 160 }}>
                  {ACCOUNT_TYPES.map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
                </TextField>
                <TextField select label="Currency" size="small" value={accountForm.currency} onChange={(e) => setAccountForm({ ...accountForm, currency: e.target.value })} sx={{ width: 120 }}>
                  {["USD", "TZS", "KES", "UGX", "EUR", "GBP"].map((c) => <MenuItem key={c} value={c}>{c}</MenuItem>)}
                </TextField>
                <Button variant="contained" startIcon={<AddIcon />} onClick={() => accountMut.mutate()} disabled={!accountForm.code || !accountForm.name}>Add Account</Button>
              </Stack>
              {chartMsg && <Typography variant="body2" color={chartMsg.type === "error" ? "error" : "success.main"} sx={{ mb: 2 }}>{chartMsg.text}</Typography>}

              {groupedAccounts.length ? groupedAccounts.map((group) => (
                <Box key={group.type} sx={{ mb: 2 }}>
                  <Typography variant="overline" color="primary" fontWeight={700}>{group.type.toUpperCase()}</Typography>
                  <Stack spacing={1} sx={{ mt: 1 }}>
                    {group.items.map((a) => {
                      const bal = Number(a.balance ?? 0);
                      return (
                        <Box key={String(a.id)} sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 1 }}>
                          <Stack direction="row" spacing={2} alignItems="center">
                            <Typography variant="body2" color="text.secondary" sx={{ width: 70 }}>{String(a.code)}</Typography>
                            <Typography variant="body2" sx={{ flex: 1 }}>{String(a.name)}</Typography>
                            <Typography variant="caption" sx={{ width: 80 }}>{String(a.account_type || a.type)}</Typography>
                            <Typography variant="body2" fontWeight={600} color={bal >= 0 ? "success.main" : "error.main"} sx={{ width: 110, textAlign: "right" }}>
                              {formatMoney(Math.abs(bal))}
                            </Typography>
                          </Stack>
                        </Box>
                      );
                    })}
                  </Stack>
                </Box>
              )) : (
                <Typography color="text.secondary">{chartQ.isLoading ? "Loading…" : "No accounts."}</Typography>
              )}
            </>
          ),
        },
        {
          id: "limits",
          label: "Expense Limits",
          content: (
            <Stack spacing={2}>
              <Stack direction="row" spacing={2} flexWrap="wrap">
                <TextField select label="Role" value={limitForm.role} onChange={(e) => setLimitForm({ ...limitForm, role: e.target.value })} sx={{ minWidth: 140 }}>
                  {ROLES.map((r) => <MenuItem key={r} value={r}>{r}</MenuItem>)}
                </TextField>
                <TextField select label="User (optional)" value={limitForm.user_id} onChange={(e) => setLimitForm({ ...limitForm, user_id: e.target.value })} sx={{ minWidth: 180 }}>
                  <MenuItem value="">Role-wide</MenuItem>
                  {((usersQ.data as Record<string, unknown>[]) ?? []).map((u) => (
                    <MenuItem key={String(u.id)} value={String(u.id)}>{String(u.full_name || u.email)}</MenuItem>
                  ))}
                </TextField>
                <TextField select label="Category" value={limitForm.category} onChange={(e) => setLimitForm({ ...limitForm, category: e.target.value })} sx={{ minWidth: 140 }}>
                  <MenuItem value="all">All categories</MenuItem>
                  {EXPENSE_CATEGORIES.map((c) => <MenuItem key={c} value={c}>{c}</MenuItem>)}
                </TextField>
                <TextField type="number" label="Daily" value={limitForm.daily} onChange={(e) => setLimitForm({ ...limitForm, daily: Number(e.target.value) })} />
                <TextField type="number" label="Monthly" value={limitForm.monthly} onChange={(e) => setLimitForm({ ...limitForm, monthly: Number(e.target.value) })} />
                <TextField type="number" label="Yearly" value={limitForm.yearly} onChange={(e) => setLimitForm({ ...limitForm, yearly: Number(e.target.value) })} />
              </Stack>
              <Button variant="contained" onClick={() => limitMut.mutate()}>Save limit</Button>
              <DataTable
                columns={[
                  { id: "role", label: "Role" },
                  { id: "user_id", label: "User ID" },
                  { id: "category", label: "Category" },
                  { id: "daily", label: "Daily", align: "right" },
                  { id: "monthly", label: "Monthly", align: "right" },
                  { id: "yearly", label: "Yearly", align: "right" },
                  {
                    id: "del", label: "",
                    render: (r) => (
                      <Button size="small" color="error" onClick={() => delLimitMut.mutate((r as { id: number }).id)}>Delete</Button>
                    ),
                  },
                ]}
                rows={(limitsQ.data as Record<string, unknown>[]) ?? []}
                loading={limitsQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { category?: string }).category ?? "other"),
                }}
              />
            </Stack>
          ),
        },
        {
          id: "journal",
          label: "Journal Entries",
          content: (
            <Stack spacing={2}>
              <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
                <Typography fontWeight={700} sx={{ mb: 1 }}>Post Journal Entry</Typography>
                <Stack spacing={2}>
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={2} flexWrap="wrap">
                    <TextField label="Reference" value={journalMeta.reference} onChange={(e) => setJournalMeta({ ...journalMeta, reference: e.target.value })} required sx={{ minWidth: 140 }} />
                    <TextField label="Date" type="date" value={journalMeta.date} onChange={(e) => setJournalMeta({ ...journalMeta, date: e.target.value })} InputLabelProps={{ shrink: true }} sx={{ minWidth: 140 }} />
                    <TextField label="Description" value={journalMeta.description} onChange={(e) => setJournalMeta({ ...journalMeta, description: e.target.value })} required sx={{ flex: 1, minWidth: 200 }} />
                  </Stack>
                  <Typography variant="subtitle2">Lines</Typography>
                  {journalLines.map((line, idx) => (
                    <Stack key={idx} direction={{ xs: "column", sm: "row" }} spacing={1} flexWrap="wrap">
                      <TextField select label="Account" value={line.account_id} onChange={(e) => {
                        const next = [...journalLines];
                        next[idx] = { ...next[idx], account_id: e.target.value };
                        setJournalLines(next);
                      }} sx={{ minWidth: 200, flex: 1 }}>
                        {((chartQ.data as Record<string, unknown>[]) ?? []).map((a) => (
                          <MenuItem key={String(a.id)} value={String(a.id)}>{String(a.code)} — {String(a.name)}</MenuItem>
                        ))}
                      </TextField>
                      <TextField label="Debit" type="number" value={line.debit} onChange={(e) => {
                        const next = [...journalLines];
                        next[idx] = { ...next[idx], debit: e.target.value };
                        setJournalLines(next);
                      }} sx={{ width: 110 }} />
                      <TextField label="Credit" type="number" value={line.credit} onChange={(e) => {
                        const next = [...journalLines];
                        next[idx] = { ...next[idx], credit: e.target.value };
                        setJournalLines(next);
                      }} sx={{ width: 110 }} />
                      {journalLines.length > 1 && (
                        <Button color="error" onClick={() => setJournalLines(journalLines.filter((_, i) => i !== idx))}>Remove</Button>
                      )}
                    </Stack>
                  ))}
                  <Stack direction="row" spacing={1}>
                    <Button startIcon={<AddIcon />} onClick={() => setJournalLines([...journalLines, { account_id: "", debit: "", credit: "" }])}>Add line</Button>
                    <Button
                      variant="contained"
                      onClick={() => journalMut.mutate()}
                      disabled={!journalMeta.reference.trim() || journalMut.isPending}
                    >
                      Post
                    </Button>
                  </Stack>
                </Stack>
              </Box>
              <DataTable
                columns={[
                  { id: "reference", label: "Reference" },
                  { id: "description", label: "Description" },
                  { id: "created_at", label: "Date" },
                ]}
                rows={(jeQ.data as Record<string, unknown>[]) ?? []}
                loading={jeQ.isLoading}
              />
            </Stack>
          ),
        },
        {
          id: "bills",
          label: "Bills (Payable)",
          content: (
            <Stack spacing={2}>
              <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
                <Typography fontWeight={700} sx={{ mb: 1 }}>Add Bill</Typography>
                <Stack direction={{ xs: "column", sm: "row" }} spacing={2} flexWrap="wrap" useFlexGap>
                  <TextField label="Bill number" value={billForm.bill_number} onChange={(e) => setBillForm({ ...billForm, bill_number: e.target.value })} required sx={{ minWidth: 140 }} />
                  <TextField label="Vendor" value={billForm.vendor_name} onChange={(e) => setBillForm({ ...billForm, vendor_name: e.target.value })} required sx={{ minWidth: 180 }} />
                  <TextField label="Amount" type="number" value={billForm.amount} onChange={(e) => setBillForm({ ...billForm, amount: e.target.value })} required sx={{ width: 140 }} />
                  <TextField label="Due date" type="date" value={billForm.due_date} onChange={(e) => setBillForm({ ...billForm, due_date: e.target.value })} InputLabelProps={{ shrink: true }} sx={{ minWidth: 160 }} />
                  <Button
                    variant="contained"
                    onClick={() => billMut.mutate()}
                    disabled={!billForm.bill_number.trim() || !billForm.vendor_name.trim() || billMut.isPending}
                  >
                    Save
                  </Button>
                </Stack>
              </Box>
              <DataTable
                columns={[
                  { id: "bill_number", label: "Bill #" },
                  { id: "vendor_name", label: "Vendor" },
                  { id: "amount", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { amount?: number }).amount ?? 0)) },
                  { id: "status", label: "Status" },
                  {
                    id: "pay", label: "",
                    render: (r) => (r as { status?: string }).status === "unpaid" ? (
                      <Button size="small" onClick={() => payMut.mutate((r as { id: number }).id)}>Pay</Button>
                    ) : null,
                  },
                ]}
                rows={(billsQ.data as Record<string, unknown>[]) ?? []}
                loading={billsQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
            </Stack>
          ),
        },
        {
          id: "claims",
          label: "Expense Claims",
          content: (
            <DataTable
              columns={[
                { id: "title", label: "Claim" },
                { id: "amount", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { amount?: number }).amount ?? 0)) },
                { id: "category", label: "Category" },
                { id: "status", label: "Status" },
                {
                  id: "actions", label: "",
                  render: (r) => (
                    <Stack direction="row" spacing={1}>
                      <Button size="small" variant="contained" onClick={() => approveClaimMut.mutate((r as { id: number }).id)}>Approve</Button>
                      <Button size="small" color="error" onClick={() => rejectClaimMut.mutate((r as { id: number }).id)}>Reject</Button>
                    </Stack>
                  ),
                },
              ]}
              rows={claimRows}
              loading={claimsQ.isLoading}
              emptyMessage="No pending expense claims"
            />
          ),
        },
        {
          id: "documents",
          label: "Documents",
          content: (
            <>
              <FileUpload
                category="account_doc"
                label="Upload account document"
                onComplete={(s) => { setPendingUpload({ id: s.id, token: s.token }); setDlg("doc"); }}
              />
              <DataTable
                columns={[
                  { id: "title", label: "Title" },
                  { id: "agenda", label: "Agenda" },
                  { id: "file_name", label: "File" },
                  {
                    id: "dl", label: "",
                    render: (r) => (
                      <Button
                        size="small"
                        onClick={() => downloadAccountDocument(
                          (r as { id: number }).id,
                          String((r as { file_name?: string }).file_name || ""),
                        )}
                      >
                        Download
                      </Button>
                    ),
                  },
                  {
                    id: "del", label: "",
                    render: (r) => <Button size="small" color="error" onClick={() => delDocMut.mutate((r as { id: number }).id)}>Delete</Button>,
                  },
                ]}
                rows={(docsQ.data as Record<string, unknown>[]) ?? []}
                loading={docsQ.isLoading}
              />
            </>
          ),
        },
        {
          id: "bank",
          label: "Bank Accounts",
          content: (
            <>
              <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
                <Button variant="contained" onClick={() => setDlg("bank")}>Add bank account</Button>
                <Button variant="outlined" disabled={!selectedBank} onClick={() => setDlg("tx")}>Record transaction</Button>
              </Stack>
              <DataTable
                columns={[
                  { id: "name", label: "Account" },
                  { id: "bank_name", label: "Bank" },
                  { id: "balance", label: "Balance", align: "right", render: (r) => formatMoney(Number((r as { balance?: number }).balance ?? 0)) },
                  {
                    id: "select", label: "",
                    render: (r) => (
                      <Button size="small" onClick={() => setSelectedBank((r as { id: number }).id)}>
                        {(r as { id: number }).id === selectedBank ? "Selected" : "View tx"}
                      </Button>
                    ),
                  },
                ]}
                rows={(bankQ.data as Record<string, unknown>[]) ?? []}
                loading={bankQ.isLoading}
              />
              {selectedBank && (
                <DataTable
                  columns={[
                    { id: "date", label: "Date" },
                    { id: "description", label: "Description" },
                    { id: "amount", label: "Amount", align: "right" },
                    { id: "type", label: "Type" },
                    {
                      id: "recon", label: "",
                      render: (r) => !(r as { is_reconciled?: boolean }).is_reconciled ? (
                        <Button size="small" onClick={() => reconMut.mutate((r as { id: number }).id)}>Reconcile</Button>
                      ) : "✓",
                    },
                  ]}
                  rows={(txQ.data as Record<string, unknown>[]) ?? []}
                  loading={txQ.isLoading}
                  groupBy={{
                    getKey: (r) => String((r as { type?: string }).type ?? "").toLowerCase() || "other",
                  }}
                />
              )}
            </>
          ),
        },
        {
          id: "budgets",
          label: "Budgets",
          content: (
            <>
              <Button sx={{ mb: 2 }} variant="contained" onClick={() => setDlg("budget")}>Create budget</Button>
              <DataTable
                columns={[
                  { id: "name", label: "Name" },
                  { id: "amount", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { amount?: number }).amount ?? 0)) },
                  { id: "period", label: "Period" },
                  {
                    id: "del", label: "",
                    render: (r) => <Button size="small" color="error" onClick={() => delBudgetMut.mutate((r as { id: number }).id)}>Delete</Button>,
                  },
                ]}
                rows={(budgetQ.data as Record<string, unknown>[]) ?? []}
                loading={budgetQ.isLoading}
              />
            </>
          ),
        },
        {
          id: "assets",
          label: "Assets",
          content: (
            <>
              <Button variant="contained" sx={{ mb: 2 }} onClick={() => setDlg("asset")}>Register asset</Button>
              <DataTable
                columns={[
                  { id: "name", label: "Asset" },
                  { id: "asset_type", label: "Type" },
                  { id: "purchase_date", label: "Purchased" },
                  { id: "purchase_price", label: "Cost", align: "right", render: (r) => formatMoney(Number((r as { purchase_price?: number }).purchase_price ?? 0)) },
                  { id: "book_value", label: "Book value", align: "right", render: (r) => formatMoney(Number((r as { book_value?: number }).book_value ?? (r as { purchase_price?: number }).purchase_price ?? 0)) },
                ]}
                rows={(assetsQ.data as Record<string, unknown>[]) ?? []}
                loading={assetsQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { asset_type?: string }).asset_type ?? "").toLowerCase() || "other",
                }}
              />
            </>
          ),
        },
        {
          id: "reports",
          label: "Reports",
          content: (
            <Stack spacing={2}>
              <Typography variant="subtitle1" fontWeight={600}>
                Profit &amp; Loss
              </Typography>
              <KpiGrid items={[
                { label: "Revenue", value: formatMoney(Number((plQ.data as Record<string, number> | undefined)?.revenue ?? (plQ.data as Record<string, number> | undefined)?.total_revenue ?? 0)) },
                { label: "Expenses", value: formatMoney(Number((plQ.data as Record<string, number> | undefined)?.expenses ?? (plQ.data as Record<string, number> | undefined)?.total_expenses ?? 0)) },
                { label: "Net", value: formatMoney(Number((plQ.data as Record<string, number> | undefined)?.net ?? (plQ.data as Record<string, number> | undefined)?.net_income ?? 0)) },
              ]} />
              <DataTable
                columns={[
                  { id: "key", label: "Line" },
                  { id: "value", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { value?: number }).value ?? 0)) },
                ]}
                rows={Object.entries((plQ.data as Record<string, unknown>) ?? {})
                  .filter(([, v]) => typeof v === "number")
                  .map(([key, value], i) => ({ id: i, key, value: value as number }))}
                loading={plQ.isLoading}
                emptyMessage="No P&L data"
              />
              <Divider />
              <Typography variant="subtitle1" fontWeight={600}>
                Balance Sheet
              </Typography>
              <KpiGrid items={[
                { label: "Assets", value: formatMoney(Number((bsQ.data as Record<string, number> | undefined)?.assets ?? (bsQ.data as Record<string, number> | undefined)?.total_assets ?? 0)) },
                { label: "Liabilities", value: formatMoney(Number((bsQ.data as Record<string, number> | undefined)?.liabilities ?? (bsQ.data as Record<string, number> | undefined)?.total_liabilities ?? 0)) },
                { label: "Equity", value: formatMoney(Number((bsQ.data as Record<string, number> | undefined)?.equity ?? (bsQ.data as Record<string, number> | undefined)?.total_equity ?? 0)) },
              ]} />
              <DataTable
                columns={[
                  { id: "key", label: "Line" },
                  { id: "value", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { value?: number }).value ?? 0)) },
                ]}
                rows={Object.entries((bsQ.data as Record<string, unknown>) ?? {})
                  .filter(([, v]) => typeof v === "number")
                  .map(([key, value], i) => ({ id: i, key, value: value as number }))}
                loading={bsQ.isLoading}
                emptyMessage="No balance sheet data"
              />
              <Divider />
              <Typography variant="subtitle1" fontWeight={600}>
                Required profit predictor
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Editable required monthly expenses and safety buffer (Flet Accounts → Reports).
              </Typography>
              <Stack direction="row" spacing={2} flexWrap="wrap" alignItems="center">
                <TextField
                  label="Required monthly expenses"
                  type="number"
                  size="small"
                  value={predExpenses || String(predictor?.monthly_required_expenses ?? "")}
                  onChange={(e) => setPredExpenses(e.target.value)}
                  sx={{ minWidth: 200 }}
                />
                <TextField
                  label="Safety buffer %"
                  type="number"
                  size="small"
                  value={predBuffer}
                  onChange={(e) => setPredBuffer(e.target.value)}
                  sx={{ width: 140 }}
                />
              </Stack>
              <KpiGrid
                items={[
                  {
                    label: "Payroll required",
                    value: formatMoney(Number(predictor?.payroll_required ?? 0)),
                  },
                  {
                    label: "Required profit (buffered)",
                    value: formatMoney((() => {
                      const base = Number(predExpenses || predictor?.monthly_required_expenses || 0)
                        + Number(predictor?.payroll_required ?? 0);
                      const buf = Number(predBuffer || 0) / 100;
                      return base * (1 + buf);
                    })()),
                  },
                  {
                    label: "Predicted revenue needed",
                    value: predictor?.predicted_required_revenue != null
                      ? formatMoney(Number(predictor.predicted_required_revenue))
                      : "—",
                  },
                ]}
              />
              <Divider />
              <Typography variant="body2" color="text.secondary">
                Range: {RANGE_LABELS[deptForm.range] ?? deptForm.range} · Category: {deptForm.category}
              </Typography>
              <Stack direction="row" spacing={2} flexWrap="wrap">
                <TextField select label="Category" value={deptForm.category} onChange={(e) => setDeptForm({ ...deptForm, category: e.target.value })} sx={{ minWidth: 140 }}>
                  {DEPT_CATEGORIES.map((c) => <MenuItem key={c} value={c}>{c}</MenuItem>)}
                </TextField>
                <TextField
                  select
                  label="Department"
                  value={deptForm.dept === "unassigned" ? "unassigned" : deptForm.dept}
                  onChange={(e) => setDeptForm({ ...deptForm, dept: e.target.value })}
                  sx={{ minWidth: 160 }}
                  disabled={!isAdmin}
                >
                  {isAdmin && <MenuItem value="">All departments</MenuItem>}
                  {!isAdmin && deptForm.dept === "unassigned" && (
                    <MenuItem value="unassigned">Unassigned Department</MenuItem>
                  )}
                  {((hrDeptsQ.data as Record<string, unknown>[]) ?? [])
                    .filter((d) => isAdmin || String(d.id) === deptForm.dept)
                    .map((d) => (
                      <MenuItem key={String(d.id)} value={String(d.id)}>{String(d.name)}</MenuItem>
                    ))}
                </TextField>
                <TextField select label="Range" value={deptForm.range} onChange={(e) => setDeptForm({ ...deptForm, range: e.target.value })} sx={{ minWidth: 120 }}>
                  {DEPT_RANGES.map((r) => <MenuItem key={r} value={r}>{RANGE_LABELS[r] ?? r}</MenuItem>)}
                </TextField>
                <TextField select label="Format" value={deptForm.format} onChange={(e) => setDeptForm({ ...deptForm, format: e.target.value })} sx={{ minWidth: 120 }}>
                  {DEPT_FORMATS.map((f) => <MenuItem key={f} value={f}>{f}</MenuItem>)}
                </TextField>
                <Button variant="contained" onClick={exportDept}>Export</Button>
              </Stack>
              <Stack direction="row" spacing={2} flexWrap="wrap" alignItems="center">
                <TextField label="Preset name" value={deptForm.presetName} onChange={(e) => setDeptForm({ ...deptForm, presetName: e.target.value })} />
                <Button variant="outlined" onClick={() => saveDeptPreset({
                  name: deptForm.presetName,
                  category: deptForm.category,
                  range: deptForm.range,
                  format: deptForm.format,
                  dept: deptForm.dept ? Number(deptForm.dept) : null,
                }).then(() => qc.invalidateQueries({ queryKey: ["accounts", "dept-presets"] }))}>Save preset</Button>
                <TextField select label="Saved presets" value={deptForm.presetId} onChange={(e) => setDeptForm({ ...deptForm, presetId: e.target.value })} sx={{ minWidth: 200 }}>
                  <MenuItem value="">Select…</MenuItem>
                  {((deptPresetsQ.data as Record<string, unknown>[]) ?? []).map((p) => (
                    <MenuItem key={String(p.id)} value={String(p.id)}>{String(p.name)}</MenuItem>
                  ))}
                </TextField>
                <Button variant="outlined" onClick={applyDeptPreset} disabled={!deptForm.presetId}>Apply preset</Button>
                <Button variant="outlined" color="error" disabled={!deptForm.presetId}
                  onClick={() => deleteDeptPreset(Number(deptForm.presetId)).then(() => {
                    qc.invalidateQueries({ queryKey: ["accounts", "dept-presets"] });
                    setDeptForm({ ...deptForm, presetId: "" });
                  })}>Delete preset</Button>
              </Stack>
              <KpiGrid items={Object.entries((deptPreviewQ.data as { stats?: Record<string, number> })?.stats ?? {}).map(([label, value]) => ({
                label, value: String(value),
              }))} />
              <DataTable
                columns={((deptPreviewQ.data as { headers?: string[] })?.headers ?? []).map((h) => ({ id: h, label: h }))}
                rows={((deptPreviewQ.data as { rows?: string[][] })?.rows ?? []).map((row, idx) => ({
                  id: idx,
                  ...Object.fromEntries(row.map((c, ci) => [((deptPreviewQ.data as { headers?: string[] }).headers ?? [])[ci] || `c${ci}`, c])),
                }))}
                loading={deptPreviewQ.isLoading}
              />
            </Stack>
          ),
        },
        {
          id: "owe_owed",
          label: "Owe & Owed",
          content: (
            <>
              <KpiGrid items={[
                { label: "Receivables (owed to us)", value: formatMoney(owe?.receivables_total ?? 0) },
                { label: "Payables (we owe)", value: formatMoney(owe?.payables_total ?? 0) },
                { label: "Net position", value: formatMoney(owe?.net_position ?? 0) },
                { label: "Overdue AR", value: formatMoney(owe?.overdue_ar ?? 0) },
                { label: "Overdue AP", value: formatMoney(owe?.overdue_ap ?? 0) },
              ]} />
              <DataTable
                columns={[
                  { id: "bucket", label: "Aging bucket" },
                  { id: "ar", label: "Receivables", align: "right", render: (r) => formatMoney(Number((r as { ar?: number }).ar ?? 0)) },
                  { id: "ap", label: "Payables", align: "right", render: (r) => formatMoney(Number((r as { ap?: number }).ap ?? 0)) },
                ]}
                rows={["0-30", "31-60", "61-90", "90+"].map((bucket) => ({
                  id: bucket,
                  bucket,
                  ar: owe?.ar_aging?.[bucket] ?? 0,
                  ap: owe?.ap_aging?.[bucket] ?? 0,
                }))}
                loading={oweQ.isLoading}
              />
              <DataTable
                columns={[
                  { id: "invoice_number", label: "Invoice #" },
                  { id: "customer_name", label: "Customer" },
                  { id: "total", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { total?: number }).total ?? 0)) },
                  { id: "due_date", label: "Due" },
                  { id: "status", label: "Status" },
                ]}
                rows={owe?.receivables ?? []}
                emptyMessage="No outstanding receivables"
              />
              <DataTable
                columns={[
                  { id: "bill_number", label: "Bill #" },
                  { id: "vendor_name", label: "Vendor" },
                  { id: "amount", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { amount?: number }).amount ?? 0)) },
                  { id: "due_date", label: "Due" },
                  { id: "status", label: "Status" },
                ]}
                rows={owe?.payables ?? []}
                emptyMessage="No unpaid bills"
              />
            </>
          ),
        }
      
      ]} activeTabId={accountsTab} onTabChange={setAccountsTab} />

      <Dialog open={dlg === "bank"} onClose={() => setDlg("")} maxWidth="xs" fullWidth>
        <DialogTitle>Bank account</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField label="Account name" value={bankForm.name} onChange={(e) => setBankForm({ ...bankForm, name: e.target.value })} fullWidth />
            <TextField label="Bank name" value={bankForm.bank_name} onChange={(e) => setBankForm({ ...bankForm, bank_name: e.target.value })} fullWidth />
            <TextField label="Account number" value={bankForm.account_no} onChange={(e) => setBankForm({ ...bankForm, account_no: e.target.value })} fullWidth />
          </Stack>
        </DialogContent>
        <DialogActions><Button onClick={() => setDlg("")}>Cancel</Button><Button variant="contained" onClick={() => bankMut.mutate()}>Save</Button></DialogActions>
      </Dialog>

      <Dialog open={dlg === "tx"} onClose={() => setDlg("")} maxWidth="xs" fullWidth>
        <DialogTitle>Bank transaction</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField label="Date" type="date" value={txForm.date} onChange={(e) => setTxForm({ ...txForm, date: e.target.value })} fullWidth InputLabelProps={{ shrink: true }} />
            <TextField label="Description" value={txForm.description} onChange={(e) => setTxForm({ ...txForm, description: e.target.value })} fullWidth />
            <TextField label="Amount" type="number" value={txForm.amount} onChange={(e) => setTxForm({ ...txForm, amount: e.target.value })} fullWidth />
            <TextField select label="Type" value={txForm.tx_type} onChange={(e) => setTxForm({ ...txForm, tx_type: e.target.value as "credit" | "debit" })} fullWidth>
              <MenuItem value="credit">Credit</MenuItem>
              <MenuItem value="debit">Debit</MenuItem>
            </TextField>
          </Stack>
        </DialogContent>
        <DialogActions><Button onClick={() => setDlg("")}>Cancel</Button><Button variant="contained" onClick={() => txMut.mutate()}>Save</Button></DialogActions>
      </Dialog>

      <Dialog open={dlg === "budget"} onClose={() => setDlg("")} maxWidth="xs" fullWidth>
        <DialogTitle>Budget</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField label="Name" value={budgetForm.name} onChange={(e) => setBudgetForm({ ...budgetForm, name: e.target.value })} fullWidth />
            <TextField label="Amount" type="number" value={budgetForm.amount} onChange={(e) => setBudgetForm({ ...budgetForm, amount: e.target.value })} fullWidth />
            <TextField label="Start" type="date" value={budgetForm.start_date} onChange={(e) => setBudgetForm({ ...budgetForm, start_date: e.target.value })} fullWidth InputLabelProps={{ shrink: true }} />
            <TextField label="End" type="date" value={budgetForm.end_date} onChange={(e) => setBudgetForm({ ...budgetForm, end_date: e.target.value })} fullWidth InputLabelProps={{ shrink: true }} />
          </Stack>
        </DialogContent>
        <DialogActions><Button onClick={() => setDlg("")}>Cancel</Button><Button variant="contained" onClick={() => budgetMut.mutate()}>Save</Button></DialogActions>
      </Dialog>

      <Dialog open={dlg === "doc"} onClose={() => setDlg("")} maxWidth="xs" fullWidth>
        <DialogTitle>Register document</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField label="Title" value={docForm.title} onChange={(e) => setDocForm({ ...docForm, title: e.target.value })} fullWidth />
            <TextField select label="Agenda" value={docForm.agenda} onChange={(e) => setDocForm({ ...docForm, agenda: e.target.value })} fullWidth>
              {AGENDAS.map((a) => <MenuItem key={a} value={a}>{a}</MenuItem>)}
            </TextField>
          </Stack>
        </DialogContent>
        <DialogActions><Button onClick={() => setDlg("")}>Cancel</Button><Button variant="contained" onClick={() => docMut.mutate()}>Save</Button></DialogActions>
      </Dialog>

      <Dialog open={dlg === "asset"} onClose={() => setDlg("")} maxWidth="sm" fullWidth>
        <DialogTitle>Register fixed asset</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField label="Name" value={assetForm.name} onChange={(e) => setAssetForm({ ...assetForm, name: e.target.value })} fullWidth />
            <TextField label="Type" value={assetForm.asset_type} onChange={(e) => setAssetForm({ ...assetForm, asset_type: e.target.value })} fullWidth />
            <TextField type="date" label="Purchase date" value={assetForm.purchase_date} onChange={(e) => setAssetForm({ ...assetForm, purchase_date: e.target.value })} InputLabelProps={{ shrink: true }} fullWidth />
            <TextField type="number" label="Purchase price" value={assetForm.purchase_price} onChange={(e) => setAssetForm({ ...assetForm, purchase_price: Number(e.target.value) })} fullWidth />
            <TextField type="number" label="Useful life (years)" value={assetForm.useful_life_years} onChange={(e) => setAssetForm({ ...assetForm, useful_life_years: Number(e.target.value) })} fullWidth />
          </Stack>
        </DialogContent>
        <DialogActions><Button onClick={() => setDlg("")}>Cancel</Button><Button variant="contained" onClick={() => assetMut.mutate()}>Save</Button></DialogActions>
      </Dialog>
    </div>
  );
}
