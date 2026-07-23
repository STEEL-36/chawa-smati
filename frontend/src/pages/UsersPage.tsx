import { useMemo, useState } from "react";
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  Divider, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import SectionTabs from "@/components/SectionTabs";
import DataTable from "@/components/DataTable";
import { useAuthStore } from "@/store/authStore";
import { invalidateAfterSale } from "@/utils/queryInvalidation";
import {
  approveDiscountRequest, createUser, deleteExpenseLimit, fetchDiscountRequests,
  fetchExpenseLimits, fetchUsers, rejectDiscountRequest, resetUserPassword,
  setExpenseLimit, toggleUserActive, updateDiscountSettings, updateUserRole,
} from "@/services/users";

const ALL_ROLES = [
  "admin", "manager", "accountant", "sales", "inventory", "hr",
  "restaurant_cashier", "restaurant_waiter", "restaurant_kitchen",
];
const RESTAURANT_ROLES = new Set([
  "restaurant_cashier", "restaurant_waiter", "restaurant_kitchen",
]);

/** Mirrors ui/users_view.py — inline Create Staff Account + Set Expense Limit. */
export default function UsersPage() {
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.role) || "";
  const profile = useAuthStore((s) => s.profile);
  const isAdmin = role === "admin";
  const isManager = role === "manager";

  const businessType = String(profile?.business_type ?? "").trim().toLowerCase();
  const isRestaurant =
    ["restaurant / food", "restaurant", "food", "food service"].includes(businessType)
    || businessType.includes("restaurant")
    || businessType.includes("food");
  const roleOptions = ALL_ROLES.filter((r) => isRestaurant || !RESTAURANT_ROLES.has(r));

  const [pwdOpen, setPwdOpen] = useState<number | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [form, setForm] = useState({ full_name: "", email: "", password: "", role: "sales" });
  const [limitForm, setLimitForm] = useState({ role: "sales", category: "all", daily: 0, monthly: 0, yearly: 0 });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const usersQ = useQuery({ queryKey: ["users"], queryFn: fetchUsers, enabled: isAdmin || (!isManager) });
  const limitsQ = useQuery({ queryKey: ["users", "limits"], queryFn: fetchExpenseLimits, enabled: isAdmin });
  const discountsQ = useQuery({
    queryKey: ["users", "discounts"],
    queryFn: fetchDiscountRequests,
    enabled: isAdmin || isManager,
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["users"] });

  const createMut = useMutation({
    mutationFn: () => {
      if (!form.full_name.trim() || !form.email.trim() || !form.password) {
        throw new Error("Full name, email, and password are required.");
      }
      return createUser(form);
    },
    onSuccess: () => {
      invalidate();
      setForm({ full_name: "", email: "", password: "", role: "sales" });
      setErr("");
      setMsg("User created.");
    },
    onError: (e) => setErr(String((e as Error).message || e)),
  });
  const toggleMut = useMutation({ mutationFn: toggleUserActive, onSuccess: invalidate });
  const roleMut = useMutation({
    mutationFn: ({ id, role: r }: { id: number; role: string }) => updateUserRole(id, r),
    onSuccess: invalidate,
  });
  const limitMut = useMutation({
    mutationFn: () => setExpenseLimit(limitForm),
    onSuccess: () => {
      invalidate();
      setLimitForm({ role: "sales", category: "all", daily: 0, monthly: 0, yearly: 0 });
      setMsg("Limit saved.");
    },
  });
  const delLimitMut = useMutation({ mutationFn: deleteExpenseLimit, onSuccess: invalidate });
  const pwdMut = useMutation({
    mutationFn: () => resetUserPassword(pwdOpen!, newPassword),
    onSuccess: () => { setPwdOpen(null); setNewPassword(""); setMsg("Password reset."); },
  });
  const discApproveMut = useMutation({
    mutationFn: approveDiscountRequest,
    onSuccess: () => { invalidate(); invalidateAfterSale(qc); setMsg("Discount approved."); },
  });
  const discRejectMut = useMutation({
    mutationFn: (id: number) => rejectDiscountRequest(id),
    onSuccess: () => {
      invalidate();
      qc.invalidateQueries({ queryKey: ["sales"] });
      qc.invalidateQueries({ queryKey: ["manager"] });
      setMsg("Discount rejected.");
    },
  });
  const discSettingsMut = useMutation({
    mutationFn: ({ id, pct, enabled }: { id: number; pct: number; enabled: boolean }) =>
      updateDiscountSettings(id, pct, enabled),
    onSuccess: invalidate,
  });

  const usersTab = {
    id: "users",
    label: "User Management",
    content: (
      <Stack spacing={2}>
        {isAdmin && (
          <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
            <Typography fontWeight={700} sx={{ mb: 1 }}>Create Staff Account</Typography>
            <Stack spacing={2}>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField label="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required fullWidth />
                <TextField label="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required fullWidth />
              </Stack>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField label="Password" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required fullWidth />
                <TextField select label="Role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} fullWidth>
                  {roleOptions.map((r) => <MenuItem key={r} value={r}>{r}</MenuItem>)}
                </TextField>
              </Stack>
              <Button
                variant="contained"
                onClick={() => createMut.mutate()}
                disabled={createMut.isPending || !form.full_name.trim() || !form.email.trim() || !form.password}
                sx={{ alignSelf: "flex-start" }}
              >
                Create
              </Button>
              {err && <Alert severity="error" onClose={() => setErr("")}>{err}</Alert>}
            </Stack>
          </Box>
        )}
        <Divider />
        <Typography fontWeight={600}>Staff list</Typography>
        <DataTable
          columns={[
            { id: "full_name", label: "Name" },
            { id: "email", label: "Email" },
            {
              id: "role",
              label: "Role",
              render: (r) => (
                <TextField
                  select
                  size="small"
                  value={(r as { role?: string }).role || "sales"}
                  onChange={(e) => roleMut.mutate({ id: (r as { id: number }).id, role: e.target.value })}
                  disabled={!isAdmin}
                >
                  {roleOptions.map((ro) => <MenuItem key={ro} value={ro}>{ro}</MenuItem>)}
                </TextField>
              ),
            },
            {
              id: "discount",
              label: "Discount %",
              render: (r) => (
                <TextField
                  size="small"
                  type="number"
                  defaultValue={(r as { discount_percentage?: number }).discount_percentage ?? 0}
                  disabled={!isAdmin}
                  onBlur={(e) => discSettingsMut.mutate({
                    id: (r as { id: number }).id,
                    pct: Number(e.target.value),
                    enabled: Number(e.target.value) > 0,
                  })}
                  sx={{ width: 80 }}
                />
              ),
            },
            {
              id: "is_active",
              label: "Active",
              render: (r) => (
                <Chip size="small" label={(r as { is_active?: boolean }).is_active ? "Active" : "Inactive"} />
              ),
            },
            {
              id: "actions",
              label: "",
              render: (r) => isAdmin ? (
                <Stack direction="row" spacing={1}>
                  <Button size="small" onClick={() => toggleMut.mutate((r as { id: number }).id)}>Toggle</Button>
                  <Button size="small" onClick={() => setPwdOpen((r as { id: number }).id)}>Reset pwd</Button>
                </Stack>
              ) : null,
            },
          ]}
          rows={(usersQ.data as Record<string, unknown>[]) ?? []}
          loading={usersQ.isLoading}
          groupBy={{
            getKey: (r) => String((r as { role?: string }).role ?? "").toLowerCase() || "unknown",
          }}
        />
      </Stack>
    ),
  };

  const limitsTab = {
    id: "limits",
    label: "Expense Limits",
    content: (
      <Stack spacing={2}>
        <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
          <Typography fontWeight={700} sx={{ mb: 1 }}>Set Expense Limit</Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2} flexWrap="wrap" useFlexGap>
            <TextField select label="Role" value={limitForm.role} onChange={(e) => setLimitForm({ ...limitForm, role: e.target.value })} sx={{ minWidth: 140 }}>
              {roleOptions.map((r) => <MenuItem key={r} value={r}>{r}</MenuItem>)}
            </TextField>
            <TextField label="Category" value={limitForm.category} onChange={(e) => setLimitForm({ ...limitForm, category: e.target.value })} sx={{ minWidth: 140 }} />
            <TextField type="number" label="Daily" value={limitForm.daily} onChange={(e) => setLimitForm({ ...limitForm, daily: Number(e.target.value) })} sx={{ width: 110 }} />
            <TextField type="number" label="Monthly" value={limitForm.monthly} onChange={(e) => setLimitForm({ ...limitForm, monthly: Number(e.target.value) })} sx={{ width: 110 }} />
            <TextField type="number" label="Yearly" value={limitForm.yearly} onChange={(e) => setLimitForm({ ...limitForm, yearly: Number(e.target.value) })} sx={{ width: 110 }} />
            <Button variant="contained" onClick={() => limitMut.mutate()} disabled={limitMut.isPending}>Save Limit</Button>
          </Stack>
        </Box>
        <DataTable
          columns={[
            { id: "role", label: "Role" },
            { id: "category", label: "Category" },
            { id: "daily", label: "Daily", align: "right" as const },
            { id: "monthly", label: "Monthly", align: "right" as const },
            { id: "yearly", label: "Yearly", align: "right" as const },
            {
              id: "del",
              label: "",
              render: (r) => (
                <Button size="small" color="error" onClick={() => delLimitMut.mutate((r as { id: number }).id)}>Delete</Button>
              ),
            },
          ]}
          rows={(limitsQ.data as Record<string, unknown>[]) ?? []}
          loading={limitsQ.isLoading}
          groupBy={{
            getKey: (r) => String((r as { category?: string }).category ?? (r as { role?: string }).role ?? "other"),
          }}
        />
      </Stack>
    ),
  };

  const discountsTab = {
    id: "discounts",
    label: "Discount Requests",
    content: (
      <DataTable
        columns={[
          { id: "product_name", label: "Product" },
          { id: "discount_percentage", label: "Discount %" },
          { id: "status", label: "Status" },
          {
            id: "actions",
            label: "",
            render: (r) => (r as { status?: string }).status === "pending" ? (
              <Stack direction="row" spacing={1}>
                <Button size="small" variant="contained" onClick={() => discApproveMut.mutate((r as { id: number }).id)}>Approve</Button>
                <Button size="small" color="error" onClick={() => discRejectMut.mutate((r as { id: number }).id)}>Reject</Button>
              </Stack>
            ) : null,
          },
        ]}
        rows={(discountsQ.data as Record<string, unknown>[]) ?? []}
        loading={discountsQ.isLoading}
        groupBy={{
          getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
        }}
      />
    ),
  };

  const tabs = useMemo(() => {
    if (isAdmin) return [usersTab, limitsTab, discountsTab];
    if (isManager) return [discountsTab];
    return [usersTab];
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAdmin, isManager, usersQ.data, limitsQ.data, discountsQ.data, usersQ.isLoading, limitsQ.isLoading, discountsQ.isLoading, form, limitForm, err]);

  return (
    <div>
      <PageHeader title="Staff Accounts" subtitle="Staff Accounts & Permissions" />
      {msg && <Alert severity="success" sx={{ mb: 2 }} onClose={() => setMsg("")}>{msg}</Alert>}
      <SectionTabs tabs={tabs} />

      <Dialog open={pwdOpen !== null} onClose={() => setPwdOpen(null)} maxWidth="xs" fullWidth>
        <DialogTitle>Reset password</DialogTitle>
        <DialogContent>
          <TextField
            label="New password"
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            fullWidth
            sx={{ mt: 1 }}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPwdOpen(null)}>Cancel</Button>
          <Button variant="contained" onClick={() => pwdMut.mutate()} disabled={!newPassword}>Reset</Button>
        </DialogActions>
      </Dialog>
    </div>
  );
}
