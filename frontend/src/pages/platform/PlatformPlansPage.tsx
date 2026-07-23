import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Box, Button, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, FormGroup, Stack, TextField, Typography,
} from "@mui/material";
import DataTable from "@/components/DataTable";
import {
  createPlatformPlan, deletePlatformPlan, fetchModuleCatalog, fetchPlatformPlans, updatePlatformPlan,
} from "@/services/platformApi";

const MODULES = ["sales", "inventory", "accounts", "crm", "hr", "payroll", "restaurant", "documents", "reports"];

export default function PlatformPlansPage() {
  const qc = useQueryClient();
  const [dlg, setDlg] = useState<"create" | "edit" | null>(null);
  const [editId, setEditId] = useState<number | null>(null);
  const [form, setForm] = useState({
    code: "", name: "", max_users: 5, max_storage_mb: 5120, max_branches: 1,
    max_employees: 50, max_reports: 10, price_monthly: 0, enabled_modules: [] as string[],
  });

  const { data, isLoading } = useQuery({ queryKey: ["platform", "plans"], queryFn: fetchPlatformPlans });
  const modQ = useQuery({ queryKey: ["platform", "modules"], queryFn: fetchModuleCatalog });
  const plans = (data as Record<string, unknown>[]) || [];
  const labels = (modQ.data as { labels?: Record<string, string> })?.labels || {};

  const saveMut = useMutation({
    mutationFn: () => (editId ? updatePlatformPlan(editId, form) : createPlatformPlan(form)),
    onSuccess: () => { setDlg(null); qc.invalidateQueries({ queryKey: ["platform", "plans"] }); },
  });

  const openEdit = (p: Record<string, unknown>) => {
    setEditId(p.id as number);
    setForm({
      code: String(p.code), name: String(p.name),
      max_users: Number(p.max_users), max_storage_mb: Number(p.max_storage_mb),
      max_branches: Number(p.max_branches), max_employees: Number(p.max_employees || 50),
      max_reports: Number(p.max_reports), price_monthly: Number(p.price_monthly),
      enabled_modules: (p.enabled_modules as string[]) || [],
    });
    setDlg("edit");
  };

  const toggleMod = (m: string) => {
    setForm((f) => ({
      ...f,
      enabled_modules: f.enabled_modules.includes(m)
        ? f.enabled_modules.filter((x) => x !== m)
        : [...f.enabled_modules, m],
    }));
  };

  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" sx={{ mb: 2 }}>
        <Typography variant="h5" fontWeight={600}>Plans & Feature Licensing</Typography>
        <Button variant="contained" onClick={() => { setEditId(null); setDlg("create"); }}>Create Plan</Button>
      </Stack>

      {isLoading ? <Typography>Loading…</Typography> : (
        <DataTable
          columns={[
            { id: "name", label: "Plan" },
            { id: "code", label: "Code" },
            { id: "max_users", label: "Users" },
            { id: "max_storage_mb", label: "Storage MB" },
            { id: "max_branches", label: "Branches" },
            { id: "max_employees", label: "Employees" },
            { id: "modules", label: "Modules", render: (r) => ((r as { enabled_modules?: string[] }).enabled_modules || []).join(", ") },
            { id: "price_monthly", label: "Price/mo" },
            {
              id: "actions", label: "Actions",
              render: (r) => (
                <Stack direction="row" spacing={1}>
                  <Button size="small" onClick={() => openEdit(r as Record<string, unknown>)}>Edit</Button>
                  <Button size="small" color="error" onClick={() => deletePlatformPlan((r as { id: number }).id).then(() => qc.invalidateQueries({ queryKey: ["platform", "plans"] }))}>Delete</Button>
                </Stack>
              ),
            },
          ]}
          rows={plans}
        />
      )}

      <Dialog open={!!dlg} onClose={() => setDlg(null)} maxWidth="sm" fullWidth>
        <DialogTitle>{dlg === "edit" ? "Edit Plan" : "Create Plan"}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField label="Code" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} disabled={dlg === "edit"} />
            <TextField label="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <Stack direction="row" spacing={1}>
              <TextField type="number" label="Max users" value={form.max_users} onChange={(e) => setForm({ ...form, max_users: Number(e.target.value) })} />
              <TextField type="number" label="Storage MB" value={form.max_storage_mb} onChange={(e) => setForm({ ...form, max_storage_mb: Number(e.target.value) })} />
            </Stack>
            <Stack direction="row" spacing={1}>
              <TextField type="number" label="Branches" value={form.max_branches} onChange={(e) => setForm({ ...form, max_branches: Number(e.target.value) })} />
              <TextField type="number" label="Employees" value={form.max_employees} onChange={(e) => setForm({ ...form, max_employees: Number(e.target.value) })} />
              <TextField type="number" label="Reports" value={form.max_reports} onChange={(e) => setForm({ ...form, max_reports: Number(e.target.value) })} />
            </Stack>
            <TextField type="number" label="Price/month" value={form.price_monthly} onChange={(e) => setForm({ ...form, price_monthly: Number(e.target.value) })} />
            <Typography variant="subtitle2">Enabled modules</Typography>
            <FormGroup>
              {MODULES.map((m) => (
                <FormControlLabel key={m} control={<Checkbox checked={form.enabled_modules.includes(m)} onChange={() => toggleMod(m)} />} label={labels[m] || m} />
              ))}
            </FormGroup>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDlg(null)}>Cancel</Button>
          <Button variant="contained" onClick={() => saveMut.mutate()}>Save</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
