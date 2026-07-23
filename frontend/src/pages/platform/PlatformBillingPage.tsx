import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Box, Button, Dialog, DialogActions, DialogContent, DialogTitle,
  Grid, Stack, TextField, Typography,
} from "@mui/material";
import DataTable from "@/components/DataTable";
import StatCard from "@/components/platform/StatCard";
import PlatformQueryGuard from "@/components/platform/PlatformQueryGuard";
import {
  approvePayment, createPayment, extendSubscription, fetchBillingSummary,
  fetchPlatformBilling, issueCredit,
} from "@/services/platformApi";

export default function PlatformBillingPage() {
  const qc = useQueryClient();
  const [payDlg, setPayDlg] = useState(false);
  const [creditDlg, setCreditDlg] = useState(false);
  const [extendId, setExtendId] = useState<number | null>(null);
  const [extendDays, setExtendDays] = useState(30);
  const [payForm, setPayForm] = useState({ subscription_id: 0, amount: 0, notes: "" });
  const [creditForm, setCreditForm] = useState({ subscription_id: 0, amount: 0, notes: "" });

  const { data, isLoading, isError, error } = useQuery({ queryKey: ["platform", "billing"], queryFn: fetchPlatformBilling });
  const summaryQ = useQuery({ queryKey: ["platform", "billing-summary"], queryFn: fetchBillingSummary });

  const approveMut = useMutation({
    mutationFn: (id: number) => approvePayment(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform", "billing"] }),
  });
  const payMut = useMutation({
    mutationFn: () => createPayment(payForm),
    onSuccess: () => { setPayDlg(false); qc.invalidateQueries({ queryKey: ["platform", "billing"] }); },
  });
  const creditMut = useMutation({
    mutationFn: () => issueCredit(creditForm),
    onSuccess: () => { setCreditDlg(false); qc.invalidateQueries({ queryKey: ["platform", "billing"] }); },
  });
  const extendMut = useMutation({
    mutationFn: () => extendSubscription(extendId!, extendDays),
    onSuccess: () => { setExtendId(null); qc.invalidateQueries({ queryKey: ["platform", "billing"] }); },
  });

  const billing = data as { payments?: Record<string, unknown>[]; subscriptions?: Record<string, unknown>[] };
  const payments = billing?.payments || [];
  const subs = billing?.subscriptions || [];
  const summary = summaryQ.data as Record<string, number> | undefined;

  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Typography variant="h5" fontWeight={600}>Billing Center</Typography>
        <Stack direction="row" spacing={1}>
          <Button variant="outlined" onClick={() => setPayDlg(true)}>Record Payment</Button>
          <Button variant="outlined" onClick={() => setCreditDlg(true)}>Issue Credit</Button>
        </Stack>
      </Stack>

      <PlatformQueryGuard isLoading={isLoading} isError={isError} error={error as Error}>
      <Grid container spacing={2} sx={{ mb: 3 }}>
        <Grid item xs={6} md={3}><StatCard label="Revenue (approved)" value={`$${summary?.revenue_approved ?? 0}`} /></Grid>
        <Grid item xs={6} md={3}><StatCard label="Outstanding" value={`$${summary?.outstanding ?? 0}`} /></Grid>
        <Grid item xs={6} md={3}><StatCard label="Expiring (30d)" value={summary?.expiring_subscriptions ?? 0} /></Grid>
        <Grid item xs={6} md={3}><StatCard label="Payments" value={summary?.payment_count ?? 0} /></Grid>
      </Grid>

      <Typography variant="subtitle1" fontWeight={600} sx={{ mb: 1 }}>Subscriptions</Typography>
      <DataTable
          columns={[
            { id: "organization_name", label: "Tenant" },
            { id: "plan", label: "Plan" },
            { id: "status", label: "Status" },
            { id: "renewal_at", label: "Renewal" },
            {
              id: "actions", label: "Actions",
              render: (r) => (
                <Button size="small" onClick={() => setExtendId((r as { id: number }).id)}>Extend</Button>
              ),
            },
          ]}
          rows={subs}
          groupBy={{
            getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
          }}
      />

      <Typography variant="subtitle1" fontWeight={600} sx={{ mt: 3, mb: 1 }}>Payments</Typography>
      <DataTable
        columns={[
          { id: "id", label: "ID" },
          { id: "organization_id", label: "Org" },
          { id: "amount", label: "Amount" },
          { id: "status", label: "Status" },
          { id: "notes", label: "Notes" },
          {
            id: "actions", label: "Actions",
            render: (r) => {
              const id = (r as { id: number }).id;
              const st = (r as { status?: string }).status;
              return st === "pending" ? (
                <Button size="small" onClick={() => approveMut.mutate(id)}>Approve</Button>
              ) : null;
            },
          },
        ]}
        rows={payments}
        groupBy={{
          getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
        }}
      />
      </PlatformQueryGuard>

      <Dialog open={payDlg} onClose={() => setPayDlg(false)}>
        <DialogTitle>Record Payment</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1, minWidth: 320 }}>
            <TextField type="number" label="Subscription ID" value={payForm.subscription_id || ""} onChange={(e) => setPayForm({ ...payForm, subscription_id: Number(e.target.value) })} />
            <TextField type="number" label="Amount" value={payForm.amount || ""} onChange={(e) => setPayForm({ ...payForm, amount: Number(e.target.value) })} />
            <TextField label="Notes" value={payForm.notes} onChange={(e) => setPayForm({ ...payForm, notes: e.target.value })} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPayDlg(false)}>Cancel</Button>
          <Button variant="contained" onClick={() => payMut.mutate()}>Save</Button>
        </DialogActions>
      </Dialog>

      <Dialog open={creditDlg} onClose={() => setCreditDlg(false)}>
        <DialogTitle>Issue Credit</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1, minWidth: 320 }}>
            <TextField type="number" label="Subscription ID" value={creditForm.subscription_id || ""} onChange={(e) => setCreditForm({ ...creditForm, subscription_id: Number(e.target.value) })} />
            <TextField type="number" label="Amount" value={creditForm.amount || ""} onChange={(e) => setCreditForm({ ...creditForm, amount: Number(e.target.value) })} />
            <TextField label="Notes" value={creditForm.notes} onChange={(e) => setCreditForm({ ...creditForm, notes: e.target.value })} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setCreditDlg(false)}>Cancel</Button>
          <Button variant="contained" onClick={() => creditMut.mutate()}>Issue</Button>
        </DialogActions>
      </Dialog>

      <Dialog open={!!extendId} onClose={() => setExtendId(null)}>
        <DialogTitle>Extend Subscription #{extendId}</DialogTitle>
        <DialogContent>
          <TextField type="number" label="Days" value={extendDays} onChange={(e) => setExtendDays(Number(e.target.value))} sx={{ mt: 1 }} />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setExtendId(null)}>Cancel</Button>
          <Button variant="contained" onClick={() => extendMut.mutate()}>Extend</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
