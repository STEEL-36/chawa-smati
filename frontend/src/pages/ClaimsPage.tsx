import { useState } from "react";
import { Alert, Box, Button, Divider, MenuItem, Stack, TextField, Typography } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import { fetchMyClaims, submitClaim } from "@/services/claims";
import { apiErrorMessage, formatMoney } from "@/utils/format";
import { invalidateAfterClaim } from "@/utils/queryInvalidation";

const CATEGORIES = ["Transport", "Meals", "Accommodation", "Supplies", "Other"];

/** Mirrors ui/claims_view.py build_my_claims — inline Submit Expense Claim + list. */
export default function ClaimsPage() {
  const qc = useQueryClient();
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [form, setForm] = useState({
    title: "", amount: 0, category: "Other",
    date: new Date().toISOString().slice(0, 10), receipt_note: "",
  });

  const { data, isLoading, error: loadError } = useQuery({
    queryKey: ["claims", "mine"],
    queryFn: fetchMyClaims,
  });

  const needsEmployeeLink = !!loadError && /employee/i.test(apiErrorMessage(loadError));

  const submitMut = useMutation({
    mutationFn: () => {
      if (!form.title.trim()) throw new Error("Title required.");
      if (!(form.amount > 0)) throw new Error("Amount must be greater than 0.");
      return submitClaim(form);
    },
    onSuccess: () => {
      invalidateAfterClaim(qc);
      setForm({
        title: "", amount: 0, category: "Other",
        date: new Date().toISOString().slice(0, 10), receipt_note: "",
      });
      setError("");
      setOk("Claim submitted for review.");
    },
    onError: (e) => { setOk(""); setError(apiErrorMessage(e)); },
  });

  return (
    <div>
      <PageHeader title="My Claims" />

      {needsEmployeeLink ? (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Your user account is not linked to an employee record yet. Ask an administrator or HR
          manager to add your employee profile using the same email address.
        </Alert>
      ) : (
        <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 3 }}>
          <Typography fontWeight={700} sx={{ mb: 0.5 }}>Submit Expense Claim</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Your claim will be reviewed by a manager or the accounts team.
          </Typography>
          <Stack spacing={2}>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <TextField
                label="Title"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
                fullWidth
              />
              <TextField
                label="Amount"
                type="number"
                value={form.amount}
                onChange={(e) => setForm({ ...form, amount: +e.target.value })}
                sx={{ width: { sm: 160 }, minWidth: 120 }}
              />
              <TextField
                select
                label="Category"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                sx={{ minWidth: 160 }}
              >
                {CATEGORIES.map((c) => <MenuItem key={c} value={c}>{c}</MenuItem>)}
              </TextField>
            </Stack>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <TextField
                label="Date"
                type="date"
                value={form.date}
                onChange={(e) => setForm({ ...form, date: e.target.value })}
                InputLabelProps={{ shrink: true }}
                sx={{ minWidth: 180 }}
              />
              <TextField
                label="Receipt note"
                value={form.receipt_note}
                onChange={(e) => setForm({ ...form, receipt_note: e.target.value })}
                fullWidth
              />
            </Stack>
            <Stack direction="row" spacing={2} alignItems="center">
              <Button
                variant="contained"
                color="warning"
                onClick={() => submitMut.mutate()}
                disabled={submitMut.isPending || !form.title.trim()}
              >
                Submit Claim
              </Button>
            </Stack>
            {error && <Alert severity="error" onClose={() => setError("")}>{error}</Alert>}
            {ok && <Alert severity="success" onClose={() => setOk("")}>{ok}</Alert>}
          </Stack>
        </Box>
      )}

      <Divider sx={{ mb: 2 }} />
      <Typography fontWeight={700} sx={{ mb: 1 }}>My Claims</Typography>
      <DataTable
        columns={[
          { id: "title", label: "Title" },
          { id: "category", label: "Category" },
          { id: "amount", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { amount?: number }).amount ?? 0)) },
          { id: "status", label: "Status" },
          { id: "date", label: "Date" },
        ]}
        rows={(data as Record<string, unknown>[]) ?? []}
        loading={isLoading}
        error={!needsEmployeeLink && loadError ? apiErrorMessage(loadError) : null}
        emptyMessage="No claims yet"
      />
    </div>
  );
}
