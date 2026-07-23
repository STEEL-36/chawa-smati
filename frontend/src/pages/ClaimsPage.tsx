import React, { useState } from "react";
import { Alert, Box, Button, Divider, MenuItem, Stack, TextField, Typography } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import { fetchMyClaims, submitClaim } from "@/services/claims";
import { apiErrorMessage, formatDate, formatMoney } from "@/utils/format";
import { invalidateAfterClaim } from "@/utils/queryInvalidation";

const CATEGORIES = ["Transport", "Meals", "Accommodation", "Supplies", "Other"];

const getTodayDateStr = () => new Date().toLocaleDateString("en-CA");

/** Mirrors ui/claims_view.py build_my_claims — inline Submit Expense Claim + list. */
export default function ClaimsPage() {
  const qc = useQueryClient();
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [form, setForm] = useState<{
    title: string;
    amount: number | "";
    category: string;
    date: string;
    receipt_note: string;
  }>({
    title: "",
    amount: "",
    category: "Other",
    date: getTodayDateStr(),
    receipt_note: "",
  });

  const { data, isLoading, error: loadError } = useQuery({
    queryKey: ["claims", "mine"],
    queryFn: fetchMyClaims,
  });

  const needsEmployeeLink = !!loadError && /employee/i.test(apiErrorMessage(loadError));
  const parsedAmount = typeof form.amount === "number" ? form.amount : Number(form.amount || 0);

  const submitMut = useMutation({
    mutationFn: () => {
      if (!form.title.trim()) throw new Error("Title required.");
      if (!(parsedAmount > 0)) throw new Error("Amount must be greater than 0.");
      return submitClaim({ ...form, amount: parsedAmount });
    },
    onSuccess: () => {
      invalidateAfterClaim(qc);
      setForm({
        title: "",
        amount: "",
        category: "Other",
        date: getTodayDateStr(),
        receipt_note: "",
      });
      setError("");
      setOk("Claim submitted for review.");
    },
    onError: (e: unknown) => { setOk(""); setError(apiErrorMessage(e)); },
  });

  const claimsRows: Record<string, unknown>[] = Array.isArray(data)
    ? (data as Record<string, unknown>[])
    : Array.isArray((data as { claims?: unknown[] })?.claims)
      ? ((data as { claims: Record<string, unknown>[] }).claims)
      : [];

  return (
    <div>
      <PageHeader title="My Claims" />

      {needsEmployeeLink ? (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Your user account is not linked to an employee record yet. Ask an administrator or HR
          manager to add your employee profile using the same email address.
        </Alert>
      ) : (
        <>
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
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, title: e.target.value })}
                  required
                  fullWidth
                />
                <TextField
                  label="Amount"
                  type="number"
                  value={form.amount}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, amount: e.target.value === "" ? "" : Number(e.target.value) })}
                  sx={{ width: { sm: 160 }, minWidth: 120 }}
                />
                <TextField
                  select
                  label="Category"
                  value={form.category}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, category: e.target.value })}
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
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, date: e.target.value })}
                  InputLabelProps={{ shrink: true }}
                  sx={{ minWidth: 180 }}
                />
                <TextField
                  label="Receipt note"
                  value={form.receipt_note}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, receipt_note: e.target.value })}
                  fullWidth
                />
              </Stack>
              <Stack direction="row" spacing={2} alignItems="center">
                <Button
                  variant="contained"
                  color="warning"
                  onClick={() => submitMut.mutate()}
                  disabled={submitMut.isPending || !form.title.trim() || parsedAmount <= 0}
                >
                  Submit Claim
                </Button>
              </Stack>
              {error && <Alert severity="error" onClose={() => setError("")}>{error}</Alert>}
              {ok && <Alert severity="success" onClose={() => setOk("")}>{ok}</Alert>}
            </Stack>
          </Box>

          <Divider sx={{ mb: 2 }} />
          <Typography fontWeight={700} sx={{ mb: 1 }}>My Claims</Typography>
          <DataTable
            columns={[
              { id: "title", label: "Title" },
              { id: "category", label: "Category" },
              { id: "amount", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { amount?: number }).amount ?? 0)) },
              { id: "status", label: "Status" },
              { id: "date", label: "Date", render: (r) => formatDate((r as { date?: string }).date) },
            ]}
            rows={claimsRows}
            loading={isLoading}
            error={loadError ? apiErrorMessage(loadError) : null}
            emptyMessage="No claims yet"
            groupBy={{
              getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
            }}
          />
        </>
      )}
    </div>
  );
}
