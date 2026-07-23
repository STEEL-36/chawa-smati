import { useState } from "react";
import {
  Alert, Box, Button, Divider, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import { KpiGrid } from "@/components/KpiCard";
import {
  addExpense, deleteExpense, fetchExpenseCategories, fetchExpenses, fetchExpenseTotals,
} from "@/services/expenses";
import { apiErrorMessage, formatDate, formatMoney } from "@/utils/format";
import { invalidateAfterExpense } from "@/utils/queryInvalidation";

/** Mirrors ui/main_views.py build_expenses — inline Add Expense panel + list. */
export default function ExpensesPage() {
  const qc = useQueryClient();
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [form, setForm] = useState({ title: "", amount: 0, category: "Other" });
  const [errMsg, setErrMsg] = useState("");
  const [okMsg, setOkMsg] = useState("");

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
      return addExpense(form.title, form.amount, form.category);
    },
    onSuccess: () => {
      invalidateAfterExpense(qc);
      setForm({ title: "", amount: 0, category: "Other" });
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

  const t = totalsQ.data as Record<string, number> | undefined;

  return (
    <div>
      <PageHeader title="Expenses" />
      <KpiGrid items={[
        { label: "Total expenses", value: formatMoney(t?.total ?? 0) },
        { label: "Month to date", value: formatMoney(t?.month_to_date ?? 0) },
      ]} />

      <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 3 }}>
        <Typography fontWeight={700} sx={{ mb: 1 }}>Add Expense</Typography>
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
            disabled={!form.title.trim() || !(form.amount > 0) || createMut.isPending}
          >
            Save
          </Button>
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
          { id: "amount", label: "Amount", align: "right", render: (r) => formatMoney((r as { amount: number }).amount) },
          {
            id: "created_at",
            label: "Date",
            render: (r) => formatDate((r as { created_at?: string }).created_at),
          },
          { id: "actions", label: "", align: "right", render: (r) => (
            <Button size="small" color="error" onClick={() => (r as { id: number }).id && deleteMut.mutate((r as { id: number }).id)}>Delete</Button>
          )},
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
