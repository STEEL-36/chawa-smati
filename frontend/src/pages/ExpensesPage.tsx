import { useState } from "react";
import {
  Alert, Box, Button, Divider, MenuItem, Stack, TextField, ToggleButton, ToggleButtonGroup, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import { KpiGrid } from "@/components/KpiCard";
import {
  addExpense, deleteExpense, fetchExpenseCategories, fetchExpenses, fetchExpenseTotals,
} from "@/services/expenses";
import { fetchWorkspaceConfig } from "@/services/settings";
import { apiErrorMessage, formatDate, formatMoney } from "@/utils/format";
import { invalidateAfterExpense } from "@/utils/queryInvalidation";

type HybridLine = "inventory" | "service";
type BusinessLine = HybridLine | "shared";

const LINE_LABELS: Record<BusinessLine, string> = {
  inventory: "Inventory",
  service: "Service",
  shared: "Both",
};

/** Mirrors ui/main_views.py build_expenses — inline Add Expense panel + list. */
export default function ExpensesPage() {
  const qc = useQueryClient();
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [form, setForm] = useState<{
    title: string;
    amount: number;
    category: string;
    business_line: HybridLine | "";
  }>({
    title: "",
    amount: 0,
    category: "Other",
    business_line: "",
  });
  const [errMsg, setErrMsg] = useState("");
  const [okMsg, setOkMsg] = useState("");

  const workspaceQ = useQuery({
    queryKey: ["settings", "workspace"],
    queryFn: fetchWorkspaceConfig,
    staleTime: 60_000,
  });
  const isHybrid = String(workspaceQ.data?.mode || "retail").toLowerCase() === "hybrid";

  const { data, isLoading, error } = useQuery({
    queryKey: ["expenses", page + 1, pageSize],
    queryFn: () => fetchExpenses(page + 1, pageSize),
  });
  const totalsQ = useQuery({ queryKey: ["expenses", "totals"], queryFn: fetchExpenseTotals });
  const catsQ = useQuery({ queryKey: ["expenses", "categories"], queryFn: fetchExpenseCategories });

  const createMut = useMutation({
    mutationFn: () => {
      if (!form.title.trim()) throw new Error("Title required.");
      if (!(form.amount > 0)) throw new Error("Amount must be greater than 0.");
      if (!form.category) throw new Error("Category required.");
      if (isHybrid && form.business_line !== "inventory" && form.business_line !== "service") {
        throw new Error("Choose whether this expense is Inventory or Service.");
      }
      return addExpense(
        form.title,
        form.amount,
        form.category,
        isHybrid ? (form.business_line as HybridLine) : "shared",
      );
    },
    onSuccess: () => {
      invalidateAfterExpense(qc);
      setForm({ title: "", amount: 0, category: "Other", business_line: "" });
      setErrMsg("");
      setOkMsg("Expense saved.");
    },
    onError: (err) => {
      setOkMsg("");
      setErrMsg(apiErrorMessage(err));
    },
  });
  const deleteMut = useMutation({
    mutationFn: deleteExpense,
    onSuccess: () => { invalidateAfterExpense(qc); setOkMsg("Expense deleted."); },
  });

  const t = totalsQ.data as Record<string, unknown> | undefined;
  const byLine = (t?.by_business_line ?? null) as Record<string, number> | null;
  const canSave = Boolean(
    form.title.trim()
    && form.amount > 0
    && (!isHybrid || form.business_line === "inventory" || form.business_line === "service")
    && !createMut.isPending,
  );

  return (
    <div>
      <PageHeader title="Expenses" />
      <KpiGrid items={
        isHybrid
          ? [
              { label: "Inventory expenses", value: formatMoney(byLine?.inventory ?? 0) },
              { label: "Service expenses", value: formatMoney(byLine?.service ?? 0) },
              { label: "Total (combined)", value: formatMoney(Number(t?.total ?? 0)) },
              { label: "Month to date", value: formatMoney(Number(t?.month_to_date ?? 0)) },
            ]
          : [
              { label: "Total expenses", value: formatMoney(Number(t?.total ?? 0)) },
              { label: "Month to date", value: formatMoney(Number(t?.month_to_date ?? 0)) },
            ]
      } />

      <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 3 }}>
        <Typography fontWeight={700} sx={{ mb: 1 }}>Add Expense</Typography>
        <Stack spacing={1.5}>
          {isHybrid && (
            <Box>
              <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 0.75 }}>
                This expense applies to *
              </Typography>
              <ToggleButtonGroup
                exclusive
                size="small"
                color="primary"
                value={form.business_line || null}
                onChange={(_, v: HybridLine | null) => {
                  if (v) setForm({ ...form, business_line: v });
                }}
              >
                <ToggleButton value="inventory" sx={{ textTransform: "none" }}>Inventory</ToggleButton>
                <ToggleButton value="service" sx={{ textTransform: "none" }}>Service</ToggleButton>
              </ToggleButtonGroup>
              <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.5 }}>
                Required — reduces Inventory or Service net on the Dashboard.
              </Typography>
            </Box>
          )}
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2} flexWrap="wrap" alignItems="flex-start">
            <TextField
              label="Title"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              required
              sx={{ minWidth: 200, flex: 1 }}
            />
            <TextField
              label="Amount"
              type="number"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: +e.target.value })}
              required
              sx={{ width: 140 }}
            />
            <TextField
              select
              label="Category"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              required
              sx={{ minWidth: 160 }}
            >
              {(catsQ.data ?? ["Other"]).map((c) => (
                <MenuItem key={c} value={c}>{c}</MenuItem>
              ))}
            </TextField>
            <Button
              variant="contained"
              onClick={() => createMut.mutate()}
              disabled={!canSave}
            >
              Save
            </Button>
          </Stack>
        </Stack>
        {(errMsg || createMut.isError) && (
          <Alert severity="error" sx={{ mt: 2 }} onClose={() => setErrMsg("")}>
            {errMsg || apiErrorMessage(createMut.error)}
          </Alert>
        )}
        {okMsg && (
          <Alert severity="success" sx={{ mt: 2 }} onClose={() => setOkMsg("")}>{okMsg}</Alert>
        )}
      </Box>

      <Divider sx={{ mb: 2 }} />
      <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>Expense History</Typography>
      <DataTable
        columns={[
          { id: "title", label: "Title" },
          { id: "category", label: "Category" },
          ...(isHybrid
            ? [{
                id: "business_line",
                label: "Applies to",
                render: (r: Record<string, unknown>) => {
                  const line = String(r.business_line || "shared") as BusinessLine;
                  return LINE_LABELS[line] || line;
                },
              }]
            : []),
          {
            id: "amount",
            label: "Amount",
            align: "right" as const,
            render: (r: Record<string, unknown>) => formatMoney(Number(r.amount ?? 0)),
          },
          {
            id: "created_at",
            label: "Date",
            render: (r: Record<string, unknown>) => formatDate(r.created_at as string | undefined),
          },
          {
            id: "actions",
            label: "",
            align: "right" as const,
            render: (r: Record<string, unknown>) => (
              <Button
                size="small"
                color="error"
                onClick={() => r.id != null && deleteMut.mutate(Number(r.id))}
              >
                Delete
              </Button>
            ),
          },
        ]}
        rows={data?.items ?? []}
        loading={isLoading}
        error={error ? apiErrorMessage(error) : null}
        page={page} pageSize={pageSize} total={data?.total ?? 0}
        onPageChange={setPage}
        onPageSizeChange={(s) => { setPageSize(s); setPage(0); }}
        groupBy={{
          getKey: (r) => String((r as { category?: string }).category ?? "Other"),
        }}
      />
    </div>
  );
}
