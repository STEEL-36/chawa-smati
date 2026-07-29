import { api } from "./api";

export async function fetchChartOfAccounts() {
  const { data } = await api.get("/accounts/chart");
  return data;
}

export async function createAccount(payload: {
  code: string; name: string; account_type: string; currency?: string; notes?: string;
}) {
  const { data } = await api.post("/accounts/chart", payload);
  return data;
}

export async function fetchJournals() {
  const { data } = await api.get("/accounts/journals");
  return data;
}

export async function postJournal(payload: {
  reference: string;
  date: string;
  description?: string;
  lines: { account_id: number; debit?: number; credit?: number; label?: string }[];
}) {
  const { data } = await api.post("/accounts/journals", payload);
  return data;
}

export async function fetchProfitLoss() {
  const { data } = await api.get("/accounts/reports/profit-loss");
  return data;
}

export async function fetchBalanceSheet() {
  const { data } = await api.get("/accounts/reports/balance-sheet");
  return data;
}

export async function fetchBills() {
  const { data } = await api.get("/accounts/bills");
  return data;
}

export async function createBill(payload: {
  bill_number: string; vendor_name: string; amount: number; due_date?: string; notes?: string;
}) {
  const { data } = await api.post("/accounts/bills", payload);
  return data;
}

export async function payBill(billId: number) {
  const { data } = await api.post(`/accounts/bills/${billId}/pay`);
  return data;
}

export async function fetchBankAccounts() {
  const { data } = await api.get("/accounts/bank");
  return data;
}

export async function createBankAccount(payload: {
  name: string; bank_name: string; account_no: string; currency?: string; balance?: number;
}) {
  const { data } = await api.post("/accounts/bank", payload);
  return data;
}

export async function fetchBankTransactions(bankId: number) {
  const { data } = await api.get(`/accounts/bank/${bankId}/transactions`);
  return data;
}

export async function createBankTransaction(bankId: number, payload: {
  date: string; description: string; amount: number; tx_type: "credit" | "debit";
}) {
  const { data } = await api.post(`/accounts/bank/${bankId}/transactions`, payload);
  return data;
}

export async function reconcileTransaction(txId: number) {
  const { data } = await api.post(`/accounts/bank/transactions/${txId}/reconcile`);
  return data;
}

export async function fetchBudgets() {
  const { data } = await api.get("/accounts/budgets");
  return data;
}

export async function createBudget(payload: {
  name: string; amount: number; period: string; start_date: string; end_date: string; category?: string;
}) {
  const { data } = await api.post("/accounts/budgets", payload);
  return data;
}

export async function deleteBudget(id: number) {
  await api.delete(`/accounts/budgets/${id}`);
}

export async function fetchAccountDocuments(agenda?: string) {
  const { data } = await api.get("/accounts/documents", { params: agenda ? { agenda } : {} });
  return data;
}

export async function registerAccountDocument(payload: {
  session_id: number; token: string; title: string; agenda?: string; notes?: string;
}) {
  const { data } = await api.post("/accounts/documents/from-session", payload);
  return data;
}

export async function deleteAccountDocument(docId: number) {
  await api.delete(`/accounts/documents/${docId}`);
}

export async function downloadAccountDocument(docId: number, fileName?: string) {
  const { data } = await api.get(`/accounts/documents/${docId}/download`, { responseType: "blob" });
  const blob = data as Blob;
  if (!blob || blob.size < 1) throw new Error("Empty document download.");
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = (fileName || `document-${docId}`).replace(/[/\\?%*:|"<>]/g, "-");
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export async function fetchAssets() {
  const { data } = await api.get("/accounts/assets");
  return data;
}

export interface OweOwedSummary {
  payables_total: number;
  receivables_total: number;
  net_position: number;
  overdue_ar: number;
  overdue_ap: number;
  ar_aging: Record<string, number>;
  ap_aging: Record<string, number>;
  payables: Record<string, unknown>[];
  receivables: Record<string, unknown>[];
}

function agingBucket(days: number): string {
  if (days <= 30) return "0-30";
  if (days <= 60) return "31-60";
  if (days <= 90) return "61-90";
  return "90+";
}

export async function fetchOweOwedSummary(): Promise<OweOwedSummary> {
  const [bills, invoices] = await Promise.all([
    fetchBills(),
    api.get<{ items?: Record<string, unknown>[] }>("/invoices", { params: { page: 1, page_size: 200 } }),
  ]);
  const billRows = (bills as Record<string, unknown>[]) ?? [];
  const invRows = invoices.data?.items ?? [];

  const unpaidBills = billRows.filter((b) => String(b.status ?? "").toLowerCase() === "unpaid");
  // AR: Confirmed unpaid only — exclude Draft / Paid / Cancelled.
  const outstandingInvoices = invRows.filter((x) => {
    const st = String(x.status ?? "").toLowerCase();
    if (st !== "confirmed") return false;
    return x.affects_business !== false;
  });

  const payables_total = Math.round(
    unpaidBills.reduce((s, b) => s + Number(b.amount ?? 0), 0) * 100,
  ) / 100;
  const receivables_total = Math.round(
    outstandingInvoices.reduce((s, x) => s + Number(x.total ?? 0), 0) * 100,
  ) / 100;
  const today = new Date();

  const ar_aging: Record<string, number> = { "0-30": 0, "31-60": 0, "61-90": 0, "90+": 0 };
  const ap_aging: Record<string, number> = { "0-30": 0, "31-60": 0, "61-90": 0, "90+": 0 };
  let overdue_ar = 0;
  let overdue_ap = 0;

  for (const inv of outstandingInvoices) {
    const amt = Number(inv.total ?? 0);
    const due = inv.due_date ? new Date(String(inv.due_date)) : null;
    if (due && !Number.isNaN(due.getTime())) {
      const ageDays = Math.max(Math.floor((today.getTime() - due.getTime()) / 86400000), 0);
      ar_aging[agingBucket(ageDays)] += amt;
      if (due < today) overdue_ar += amt;
    } else {
      ar_aging["0-30"] += amt;
    }
  }

  for (const b of unpaidBills) {
    const amt = Number(b.amount ?? 0);
    const due = b.due_date ? new Date(String(b.due_date)) : null;
    if (due && !Number.isNaN(due.getTime())) {
      const ageDays = Math.max(Math.floor((today.getTime() - due.getTime()) / 86400000), 0);
      ap_aging[agingBucket(ageDays)] += amt;
      if (due < today) overdue_ap += amt;
    } else {
      ap_aging["0-30"] += amt;
    }
  }

  return {
    payables_total,
    receivables_total,
    net_position: Math.round((receivables_total - payables_total) * 100) / 100,
    overdue_ar: Math.round(overdue_ar * 100) / 100,
    overdue_ap: Math.round(overdue_ap * 100) / 100,
    ar_aging,
    ap_aging,
    payables: unpaidBills,
    receivables: outstandingInvoices,
  };
}

export async function createAsset(payload: Record<string, unknown>) {
  const { data } = await api.post("/accounts/assets", payload);
  return data;
}

export async function fetchDeptReportPreview(params: {
  category?: string;
  range?: string;
  dept?: number;
}) {
  const { data } = await api.get("/accounts/department-reports/preview", { params });
  return data as { headers: string[]; rows: string[][]; stats: Record<string, number> };
}

export async function exportDeptReport(params: {
  category?: string;
  range?: string;
  dept?: number;
  format?: string;
}) {
  const { data } = await api.get("/accounts/department-reports/export", {
    params,
    responseType: "blob",
  });
  return data as Blob;
}

export async function fetchDeptPresets() {
  const { data } = await api.get("/accounts/department-reports/presets");
  return data as Record<string, unknown>[];
}

export async function saveDeptPreset(payload: Record<string, unknown>) {
  const { data } = await api.post("/accounts/department-reports/presets", payload);
  return data;
}

export async function deleteDeptPreset(id: number) {
  await api.delete(`/accounts/department-reports/presets/${id}`);
}

/** Accounts-module claim review (accountant without manager/hr) */
export async function fetchAccountsClaims(status = "draft") {
  const { data } = await api.get("/accounts/claims", { params: { status } });
  return data as Record<string, unknown>[];
}

export async function approveAccountsClaim(id: number) {
  const { data } = await api.post(`/accounts/claims/${id}/approve`);
  return data;
}

export async function rejectAccountsClaim(id: number) {
  const { data } = await api.post(`/accounts/claims/${id}/reject`);
  return data;
}

export async function fetchAccountsStaffDirectory() {
  const { data } = await api.get("/accounts/staff-directory");
  return data as { id: number; full_name: string; email: string; role: string }[];
}

/** Flet Accounts: expense limits without requiring users module. */
export async function fetchAccountsExpenseLimits() {
  const { data } = await api.get("/accounts/expense-limits");
  return data;
}

export async function setAccountsExpenseLimit(payload: Record<string, unknown>) {
  const { data } = await api.post("/accounts/expense-limits", payload);
  return data;
}

export async function deleteAccountsExpenseLimit(limitId: number) {
  await api.delete(`/accounts/expense-limits/${limitId}`);
}
