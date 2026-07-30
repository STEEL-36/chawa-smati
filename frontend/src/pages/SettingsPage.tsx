import { useEffect, useState } from "react";
import {
  Alert, Box, Button, FormControlLabel, MenuItem, Stack, Switch, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import SectionTabs from "@/components/SectionTabs";
import DataTable from "@/components/DataTable";
import FileUpload from "@/components/FileUpload";
import BrandingPreview from "@/components/settings/BrandingPreview";
import { BRANDING_PRESETS } from "@/constants/brandingPresets";
import {
  fetchBranding, fetchClaimRouting, fetchLogo, fetchMfaStatus, fetchProfile,
  fetchServicesFlags, fetchWorkspaceConfig, saveBranding, saveLogoFromSession, saveProfile,
  saveServicesFlags, saveWorkspaceConfig, setClaimRouting, disableMfa,
} from "@/services/settings";
import PlatformStudio from "@/components/settings/PlatformStudio";
import { createUser, fetchExpenseLimits, fetchUsers, resetUserPassword, setExpenseLimit, toggleUserActive, updateUserRole } from "@/services/users";
import { api } from "@/services/api";
import { login } from "@/services/auth";
import { apiErrorMessage } from "@/utils/format";
import { useAuthStore } from "@/store/authStore";

/** Mirrors models/models.py ROLES — do not invent roles. */
const ROLES = [
  "admin", "manager", "accountant", "sales", "inventory", "hr",
  "restaurant_cashier", "restaurant_waiter", "restaurant_kitchen",
];
const BUSINESS_TYPES = ["Retail", "Wholesale", "Restaurant / Food", "Services", "Manufacturing", "Freelance", "Other"];
const CURRENCIES = ["USD", "TZS", "KES", "UGX", "ZAR", "NGN", "GHS", "EUR", "GBP", "INR"];
const TIMEZONES = [
  "UTC", "Africa/Nairobi", "Africa/Dar_es_Salaam", "Africa/Kampala", "Africa/Lagos",
  "Africa/Johannesburg", "Europe/London", "Europe/Berlin", "Asia/Dubai", "Asia/Kolkata",
  "Asia/Singapore", "America/New_York", "America/Chicago", "America/Los_Angeles",
];

export default function SettingsPage() {
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.role);
  const isAdmin = role === "admin";
  const brandingQ = useQuery({ queryKey: ["settings", "branding"], queryFn: fetchBranding });
  const logoQ = useQuery({ queryKey: ["settings", "logo"], queryFn: fetchLogo });
  const profileQ = useQuery({ queryKey: ["settings", "profile"], queryFn: fetchProfile });
  const mfaQ = useQuery({ queryKey: ["settings", "mfa"], queryFn: fetchMfaStatus });
  const routingQ = useQuery({ queryKey: ["settings", "routing"], queryFn: fetchClaimRouting });
  const servicesFlagsQ = useQuery({
    queryKey: ["settings", "services"],
    queryFn: fetchServicesFlags,
    enabled: isAdmin,
  });
  const workspaceQ = useQuery({
    queryKey: ["settings", "workspace"],
    queryFn: fetchWorkspaceConfig,
    enabled: isAdmin,
  });
  const limitsQ = useQuery({ queryKey: ["users", "limits"], queryFn: fetchExpenseLimits });
  const usersQ = useQuery({ queryKey: ["users"], queryFn: fetchUsers });
  const [logoMsg, setLogoMsg] = useState("");
  const [servicesMsg, setServicesMsg] = useState("");
  const [workspaceMsg, setWorkspaceMsg] = useState("");
  const [servicesForm, setServicesForm] = useState({
    catalog: false,
    job_cards: false,
    appointments: false,
    contracts: false,
    field_service: false,
    recurring: false,
    warranty: false,
  });
  const [workspaceForm, setWorkspaceForm] = useState({
    mode: "retail",
    industry: "",
    inventory_mode: "sales",
  });

  const [form, setForm] = useState({
    brand_name: "", legal_name: "", tax_id: "", tagline: "", industry: "other",
    accent_color: "#2C3E9A", secondary_color: "#2563EB",
    support_email: "", contact: "", invoice_address: "", logo_url: "",
    favicon_url: "", website_domain: "", footer_text: "",
  });
  const [profile, setProfile] = useState({
    business_name: "", business_type: "Retail / General", currency: "TZS",
    timezone: "Africa/Dar_es_Salaam", vat_percent: 18, default_invoice_due_days: 30,
  });
  const [routeForm, setRouteForm] = useState({ from_role: "sales", to_role: "manager" });
  const [limitForm, setLimitForm] = useState({ role: "sales", category: "all", daily: 0, monthly: 0, yearly: 0 });
  const [mfaCode, setMfaCode] = useState("");
  const [mfaMsg, setMfaMsg] = useState("");
  const [mfaSecret, setMfaSecret] = useState("");
  const [mfaUri, setMfaUri] = useState("");
  const [mfaDisablePw, setMfaDisablePw] = useState("");
  const [mfaDisableCode, setMfaDisableCode] = useState("");
  const [pwForm, setPwForm] = useState({ old: "", new: "", confirm: "" });
  const [userForm, setUserForm] = useState({ full_name: "", email: "", password: "", role: "sales" });
  const [usersMsg, setUsersMsg] = useState("");
  const [previewDark, setPreviewDark] = useState(false);
  const [preset, setPreset] = useState("");

  useEffect(() => {
    if (brandingQ.data) setForm((prev) => ({ ...prev, ...(brandingQ.data as object) }));
  }, [brandingQ.data]);
  useEffect(() => {
    if (profileQ.data) setProfile((prev) => ({ ...prev, ...(profileQ.data as object) }));
  }, [profileQ.data]);
  useEffect(() => {
    if (servicesFlagsQ.data) setServicesForm((prev) => ({ ...prev, ...servicesFlagsQ.data }));
  }, [servicesFlagsQ.data]);
  useEffect(() => {
    if (workspaceQ.data) {
      setWorkspaceForm({
        mode: String(workspaceQ.data.mode || "retail"),
        industry: String(workspaceQ.data.industry || ""),
        inventory_mode: String(workspaceQ.data.inventory_mode || "sales"),
      });
    }
  }, [workspaceQ.data]);

  const saveMut = useMutation({
    mutationFn: () => saveBranding(form),
    onSuccess: async () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      await useAuthStore.getState().loadMe();
    },
  });
  const profileMut = useMutation({
    mutationFn: () => saveProfile(profile),
    onSuccess: async () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      await useAuthStore.getState().loadMe();
    },
  });
  const saveBusinessMut = useMutation({
    mutationFn: () => saveBranding({
      legal_name: form.legal_name,
      contact: form.contact,
      tax_id: form.tax_id,
      support_email: form.support_email,
      invoice_address: form.invoice_address,
      footer_text: form.footer_text,
    }),
    onSuccess: async () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      await useAuthStore.getState().loadMe();
    },
  });
  const routeMut = useMutation({
    mutationFn: () => setClaimRouting(routeForm.from_role, routeForm.to_role),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings", "routing"] }),
  });
  const limitMut = useMutation({
    mutationFn: () => setExpenseLimit(limitForm),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users", "limits"] }),
  });

  const enrollMfa = async () => {
    try {
      const { data } = await api.post("/auth/mfa/enroll");
      setMfaSecret(String(data.secret ?? ""));
      setMfaUri(String(data.provisioning_uri ?? ""));
      setMfaMsg("Scan the URI in your authenticator app, then enter the code below.");
    } catch (e) {
      setMfaMsg(apiErrorMessage(e));
    }
  };

  const verifyMfa = async () => {
    try {
      await api.post("/auth/mfa/verify", { code: mfaCode });
      setMfaMsg("MFA enabled.");
      setMfaSecret("");
      setMfaUri("");
      qc.invalidateQueries({ queryKey: ["settings", "mfa"] });
    } catch (e) {
      setMfaMsg(apiErrorMessage(e));
    }
  };

  const handleDisableMfa = async () => {
    try {
      await disableMfa(mfaDisablePw, mfaDisableCode);
      setMfaMsg("Two-factor authentication disabled.");
      setMfaDisablePw("");
      setMfaDisableCode("");
      qc.invalidateQueries({ queryKey: ["settings", "mfa"] });
    } catch (e) {
      setMfaMsg(apiErrorMessage(e));
    }
  };

  const changePassword = async () => {
    const user = useAuthStore.getState().user;
    const email = String(user?.email ?? "");
    const userId = Number(user?.id ?? 0);
    if (!email || !userId) {
      setMfaMsg("You must be signed in.");
      return;
    }
    if (!pwForm.old || !pwForm.new) {
      setMfaMsg("All password fields are required.");
      return;
    }
    if (pwForm.new !== pwForm.confirm) {
      setMfaMsg("New passwords don't match.");
      return;
    }
    try {
      await login({ email, password: pwForm.old });
      await resetUserPassword(userId, pwForm.new);
      setMfaMsg("Password changed successfully.");
      setPwForm({ old: "", new: "", confirm: "" });
    } catch (e) {
      setMfaMsg(apiErrorMessage(e));
    }
  };

  const createUserMut = useMutation({
    mutationFn: () => createUser(userForm),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      setUserForm({ full_name: "", email: "", password: "", role: "sales" });
      setUsersMsg("User created.");
    },
    onError: (e) => setUsersMsg(apiErrorMessage(e)),
  });

  const tabs = [
    {
      id: "profile",
      label: "Workspace Profile",
      content: (
        <Stack spacing={2} maxWidth={560}>
          <TextField label="Workspace Name" value={profile.business_name} onChange={(e) => setProfile({ ...profile, business_name: e.target.value })} fullWidth />
          <TextField select label="Workspace Type" value={profile.business_type} onChange={(e) => setProfile({ ...profile, business_type: e.target.value })} fullWidth>
            {BUSINESS_TYPES.map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
          </TextField>
          <TextField select label="Currency" value={profile.currency} onChange={(e) => setProfile({ ...profile, currency: e.target.value })} fullWidth>
            {CURRENCIES.map((c) => <MenuItem key={c} value={c}>{c}</MenuItem>)}
          </TextField>
          <TextField select label="Timezone" value={profile.timezone} onChange={(e) => setProfile({ ...profile, timezone: e.target.value })} fullWidth>
            {TIMEZONES.map((tz) => <MenuItem key={tz} value={tz}>{tz}</MenuItem>)}
          </TextField>
          <TextField type="number" label="Default VAT %" value={profile.vat_percent} onChange={(e) => setProfile({ ...profile, vat_percent: Number(e.target.value) })} fullWidth />
          <TextField type="number" label="Invoice Due Days" value={profile.default_invoice_due_days}
            onChange={(e) => setProfile({ ...profile, default_invoice_due_days: Number(e.target.value) })} fullWidth />
          <Button variant="contained" onClick={() => profileMut.mutate()}>Save Changes</Button>
        </Stack>
      ),
    },
    {
      id: "logo",
      label: "Company Logo",
      content: (
        <Stack spacing={2} maxWidth={560}>
          <Typography variant="body2" color="text.secondary">
            Upload your company logo. It will appear on invoices and documents.
          </Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems="flex-start">
            <Box
              sx={{
                width: 160,
                height: 160,
                border: 1,
                borderColor: "divider",
                borderRadius: 2,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                bgcolor: "action.hover",
                overflow: "hidden",
                flexShrink: 0,
              }}
            >
              {logoQ.data?.preview_url ? (
                <Box
                  component="img"
                  src={logoQ.data.preview_url}
                  alt="Logo preview"
                  sx={{ width: 160, height: 160, objectFit: "contain", bgcolor: "transparent" }}
                />
              ) : (
                <Typography variant="caption" color="text.secondary">Logo Preview</Typography>
              )}
            </Box>
            <Stack spacing={1.5} flex={1}>
              <Typography variant="body2" color="text.secondary">
                {logoQ.data?.file_name
                  ? `Current: ${logoQ.data.file_name}`
                  : "No logo uploaded."}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Supported: PNG, JPG, JPEG, SVG, WebP. Recommended: 512×512px or larger.
              </Typography>
              <FileUpload
                category="logo"
                label="Choose Logo File"
                accept="image/png,image/jpeg,image/jpg,image/svg+xml,image/webp,.png,.jpg,.jpeg,.svg,.webp"
                onComplete={async (session) => {
                  try {
                    const saved = await saveLogoFromSession(session.id, session.token);
                    setLogoMsg(`Logo saved: ${saved.file_name || session.file_name || "ok"}`);
                    await qc.invalidateQueries({ queryKey: ["settings", "logo"] });
                    await useAuthStore.getState().loadMe();
                  } catch (e) {
                    setLogoMsg(apiErrorMessage(e));
                  }
                }}
              />
              {logoMsg && (
                <Alert severity={logoMsg.startsWith("Logo saved") ? "success" : "error"}>
                  {logoMsg}
                </Alert>
              )}
            </Stack>
          </Stack>
        </Stack>
      ),
    },
    ...(isAdmin ? [{
      id: "business",
      label: "Business Details",
      content: (
        <Stack spacing={2} maxWidth={560}>
          <TextField label="Legal / registered business name" value={form.legal_name} onChange={(e) => setForm({ ...form, legal_name: e.target.value })} fullWidth />
          <TextField label="Phone number" value={form.contact} onChange={(e) => setForm({ ...form, contact: e.target.value })} fullWidth />
          <TextField label="TIN / Tax ID" value={form.tax_id} onChange={(e) => setForm({ ...form, tax_id: e.target.value })} fullWidth />
          <TextField label="Business email (on invoices)" value={form.support_email} onChange={(e) => setForm({ ...form, support_email: e.target.value })} fullWidth />
          <TextField label="Business address" value={form.invoice_address} onChange={(e) => setForm({ ...form, invoice_address: e.target.value })} multiline rows={3} fullWidth />
          <TextField label="Payment / bank details (optional)" value={form.footer_text} onChange={(e) => setForm({ ...form, footer_text: e.target.value })} multiline rows={2} fullWidth />
          <Button variant="contained" onClick={() => saveBusinessMut.mutate()}>Save Business Details</Button>
        </Stack>
      ),
    }] : []),
    ...(isAdmin ? [{
      id: "branding",
      label: "Branding Studio",
      content: (
        <Stack spacing={2} maxWidth={720}>
          <TextField select label="Industry preset" value={preset} onChange={(e) => {
            const key = e.target.value;
            setPreset(key);
            const p = BRANDING_PRESETS[key];
            if (p) setForm((prev) => ({
              ...prev,
              industry: p.industry,
              accent_color: p.accent_color,
              secondary_color: p.secondary_color,
              tagline: p.tagline,
            }));
          }} fullWidth>
            <MenuItem value="">Custom</MenuItem>
            {Object.keys(BRANDING_PRESETS).map((k) => <MenuItem key={k} value={k}>{k}</MenuItem>)}
          </TextField>
          <FormControlLabel
            control={<Switch checked={previewDark} onChange={(e) => setPreviewDark(e.target.checked)} />}
            label="Dark preview mode"
          />
          <BrandingPreview
            brandName={form.brand_name}
            tagline={form.tagline}
            accentColor={form.accent_color}
            secondaryColor={form.secondary_color}
            dark={previewDark}
          />
          <TextField label="Brand Name" value={form.brand_name} onChange={(e) => setForm({ ...form, brand_name: e.target.value })} fullWidth />
          <TextField label="Brand Tagline" value={form.tagline} onChange={(e) => setForm({ ...form, tagline: e.target.value })} fullWidth />
          <TextField select label="Industry" value={form.industry} onChange={(e) => setForm({ ...form, industry: e.target.value })} fullWidth>
            {["retail", "services", "manufacturing", "restaurant", "healthcare", "other"].map((i) => (
              <MenuItem key={i} value={i}>{i}</MenuItem>
            ))}
          </TextField>
          <Stack direction="row" spacing={2}>
            <TextField label="Primary Color" value={form.accent_color} onChange={(e) => setForm({ ...form, accent_color: e.target.value })} fullWidth />
            <TextField label="Secondary Color" value={form.secondary_color} onChange={(e) => setForm({ ...form, secondary_color: e.target.value })} fullWidth />
          </Stack>
          <TextField label="Logo URL" value={form.logo_url} onChange={(e) => setForm({ ...form, logo_url: e.target.value })} fullWidth />
          <TextField label="Favicon URL" value={form.favicon_url} onChange={(e) => setForm({ ...form, favicon_url: e.target.value })} fullWidth />
          <TextField label="Support Phone / Contact" value={form.contact} onChange={(e) => setForm({ ...form, contact: e.target.value })} fullWidth />
          <TextField label="Support Email" value={form.support_email} onChange={(e) => setForm({ ...form, support_email: e.target.value })} fullWidth />
          <TextField label="Primary Domain" value={form.website_domain} onChange={(e) => setForm({ ...form, website_domain: e.target.value })} fullWidth />
          <TextField label="Payment Notes / Bank Details (on invoices)" value={form.footer_text} onChange={(e) => setForm({ ...form, footer_text: e.target.value })} multiline rows={2} fullWidth />
          <Stack direction="row" spacing={1}>
            <Button variant="contained" onClick={() => saveMut.mutate()}>Save Brand Pack</Button>
            <Button variant="outlined" onClick={() => setForm({
              brand_name: "", legal_name: "", tax_id: "", tagline: "", industry: "other",
              accent_color: "#2C3E9A", secondary_color: "#2563EB",
              support_email: "", contact: "", invoice_address: "", logo_url: "",
              favicon_url: "", website_domain: "", footer_text: "",
            })}>Reset</Button>
          </Stack>
        </Stack>
      ),
    }] : []),
    {
      id: "users",
      label: "User Management",
      content: (
        <Stack spacing={2}>
          {isAdmin && (
            <Stack spacing={2} maxWidth={720}>
              <Typography variant="subtitle2">Create user</Typography>
              <Stack direction="row" spacing={2} flexWrap="wrap">
                <TextField label="Full name" value={userForm.full_name} onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })} sx={{ minWidth: 160 }} />
                <TextField label="Email" value={userForm.email} onChange={(e) => setUserForm({ ...userForm, email: e.target.value })} sx={{ minWidth: 180 }} />
                <TextField label="Password" type="password" value={userForm.password} onChange={(e) => setUserForm({ ...userForm, password: e.target.value })} sx={{ minWidth: 140 }} />
                <TextField select label="Role" value={userForm.role} onChange={(e) => setUserForm({ ...userForm, role: e.target.value })} sx={{ minWidth: 140 }}>
                  {ROLES.map((r) => <MenuItem key={r} value={r}>{r}</MenuItem>)}
                </TextField>
                <Button variant="contained" onClick={() => createUserMut.mutate()}>Create</Button>
              </Stack>
              {usersMsg && <Alert severity={usersMsg.includes("created") ? "success" : "error"}>{usersMsg}</Alert>}
            </Stack>
          )}
          <DataTable
            columns={[
              { id: "full_name", label: "Name" },
              { id: "email", label: "Email" },
              {
                id: "role", label: "Role",
                render: (r) => isAdmin ? (
                  <TextField select size="small" value={String((r as { role?: string }).role ?? "")}
                    onChange={(e) => updateUserRole((r as { id: number }).id, e.target.value).then(() => qc.invalidateQueries({ queryKey: ["users"] }))}>
                    {ROLES.map((role) => <MenuItem key={role} value={role}>{role}</MenuItem>)}
                  </TextField>
                ) : String((r as { role?: string }).role ?? ""),
              },
              {
                id: "is_active", label: "Active",
                render: (r) => String((r as { is_active?: boolean }).is_active !== false),
              },
              ...(isAdmin ? [{
                id: "actions", label: "",
                render: (r: Record<string, unknown>) => (
                  <Button size="small" onClick={() => toggleUserActive((r as { id: number }).id).then(() => qc.invalidateQueries({ queryKey: ["users"] }))}>
                    {(r as { is_active?: boolean }).is_active !== false ? "Disable" : "Enable"}
                  </Button>
                ),
              }] : []),
            ]}
            rows={(usersQ.data as Record<string, unknown>[]) ?? []}
            loading={usersQ.isLoading}
            groupBy={{
              getKey: (r) => String((r as { role?: string }).role ?? "").toLowerCase() || "unknown",
            }}
          />
        </Stack>
      ),
    },
    {
      id: "limits",
      label: "Expense Limits",
      content: (
        <Stack spacing={2} maxWidth={560}>
          <Stack direction="row" spacing={2} flexWrap="wrap">
            <TextField select label="Role" value={limitForm.role} onChange={(e) => setLimitForm({ ...limitForm, role: e.target.value })} sx={{ minWidth: 140 }}>
              {ROLES.map((r) => <MenuItem key={r} value={r}>{r}</MenuItem>)}
            </TextField>
            <TextField label="Category" value={limitForm.category} onChange={(e) => setLimitForm({ ...limitForm, category: e.target.value })} />
                <TextField type="number" label="Daily" value={limitForm.daily} onChange={(e) => setLimitForm({ ...limitForm, daily: Number(e.target.value) })} />
                <TextField type="number" label="Monthly" value={limitForm.monthly} onChange={(e) => setLimitForm({ ...limitForm, monthly: Number(e.target.value) })} />
                <TextField type="number" label="Yearly" value={limitForm.yearly} onChange={(e) => setLimitForm({ ...limitForm, yearly: Number(e.target.value) })} />
          </Stack>
          <Button variant="contained" onClick={() => limitMut.mutate()}>Save Limit</Button>
          <DataTable
            columns={[
              { id: "role", label: "Role" },
              { id: "category", label: "Category" },
                  { id: "daily", label: "Daily", align: "right" },
                  { id: "monthly", label: "Monthly", align: "right" },
                  { id: "yearly", label: "Yearly", align: "right" },
            ]}
            rows={(limitsQ.data as Record<string, unknown>[]) ?? []}
            groupBy={{
              getKey: (r) => String((r as { category?: string }).category ?? "other"),
            }}
          />
        </Stack>
      ),
    },
    {
      id: "routing",
      label: "Claim Routing",
      content: (
        <Stack spacing={2} maxWidth={560}>
          <Stack direction="row" spacing={2}>
            <TextField select label="From role" value={routeForm.from_role} onChange={(e) => setRouteForm({ ...routeForm, from_role: e.target.value })} fullWidth>
              {ROLES.map((r) => <MenuItem key={r} value={r}>{r}</MenuItem>)}
            </TextField>
            <TextField select label="To role" value={routeForm.to_role} onChange={(e) => setRouteForm({ ...routeForm, to_role: e.target.value })} fullWidth>
              {ROLES.map((r) => <MenuItem key={r} value={r}>{r}</MenuItem>)}
            </TextField>
          </Stack>
          <Button variant="contained" onClick={() => routeMut.mutate()}>Save routing rule</Button>
          <DataTable
            columns={[{ id: "from_role", label: "From" }, { id: "to_role", label: "To" }]}
            rows={(routingQ.data as Record<string, unknown>[]) ?? []}
          />
        </Stack>
      ),
    },
    ...(isAdmin
      ? [
          {
            id: "workspace",
            label: "Workspace",
            content: (
              <Stack spacing={2} maxWidth={560}>
                <Typography variant="body2" color="text.secondary">
                  Existing tenants default to Retail. Changing this applies service feature presets
                  for this workspace only.
                </Typography>
                {(workspaceQ.data?.recommendations || []).length > 0 && (
                  <Alert severity="info" sx={{ py: 0.5 }}>
                    <Typography variant="caption" component="div" fontWeight={600} sx={{ mb: 0.5 }}>
                      Template guidance
                    </Typography>
                    <Box component="ul" sx={{ m: 0, pl: 2 }}>
                      {(workspaceQ.data?.recommendations || []).slice(0, 4).map((r) => (
                        <li key={r}><Typography variant="caption">{r}</Typography></li>
                      ))}
                    </Box>
                  </Alert>
                )}
                {Boolean(workspaceQ.data?.process?.enabled) && (
                  <Alert severity="success" sx={{ py: 0.5 }}>
                    <Typography variant="caption" component="div" fontWeight={600} sx={{ mb: 0.5 }}>
                      {String(workspaceQ.data?.process?.label || "Industry workflow")}
                    </Typography>
                    <Typography variant="caption">
                      {(workspaceQ.data?.process?.stages || [])
                        .map((s) => s.label)
                        .join(" → ") || "Configuration-driven process"}
                    </Typography>
                  </Alert>
                )}
                <TextField
                  select
                  label="Workspace mode"
                  value={workspaceForm.mode}
                  onChange={(e) => setWorkspaceForm({ ...workspaceForm, mode: e.target.value })}
                  fullWidth
                  size="small"
                >
                  <MenuItem value="retail">Retail / Wholesale</MenuItem>
                  <MenuItem value="service">Service Business</MenuItem>
                  <MenuItem value="hybrid">Hybrid Business</MenuItem>
                </TextField>
                {(workspaceForm.mode === "service" || workspaceForm.mode === "hybrid") && (
                  <TextField
                    select
                    label="Industry template"
                    value={workspaceForm.industry}
                    onChange={(e) => setWorkspaceForm({ ...workspaceForm, industry: e.target.value })}
                    fullWidth
                    size="small"
                  >
                    {Object.entries(workspaceQ.data?.industry_labels || {
                      garage: "Garage", consultancy: "Consultancy", other: "Other",
                    }).map(([k, label]) => (
                      <MenuItem key={k} value={k}>{label}</MenuItem>
                    ))}
                  </TextField>
                )}
                <TextField
                  select
                  label="Inventory mode"
                  value={workspaceForm.inventory_mode}
                  onChange={(e) => setWorkspaceForm({ ...workspaceForm, inventory_mode: e.target.value })}
                  fullWidth
                  size="small"
                  helperText="Sales = customer stock. Internal = parts for services. None = hide inventory nav."
                >
                  <MenuItem value="sales">Sales inventory</MenuItem>
                  <MenuItem value="internal">Internal consumption</MenuItem>
                  <MenuItem value="none">No inventory</MenuItem>
                </TextField>
                <Button
                  variant="contained"
                  onClick={async () => {
                    try {
                      const data = await saveWorkspaceConfig({
                        mode: workspaceForm.mode,
                        industry: workspaceForm.industry || null,
                        inventory_mode: workspaceForm.inventory_mode,
                        apply_template: true,
                      });
                      setWorkspaceForm({
                        mode: String(data.mode || "retail"),
                        industry: String(data.industry || ""),
                        inventory_mode: String(data.inventory_mode || "sales"),
                      });
                      qc.invalidateQueries({ queryKey: ["settings", "workspace"] });
                      qc.invalidateQueries({ queryKey: ["settings", "services"] });
                      setWorkspaceMsg("Workspace configuration saved.");
                    } catch (e) {
                      setWorkspaceMsg(apiErrorMessage(e));
                    }
                  }}
                >
                  Save workspace
                </Button>
                {workspaceMsg && (
                  <Alert
                    severity={workspaceMsg.includes("saved") ? "success" : "error"}
                    onClose={() => setWorkspaceMsg("")}
                  >
                    {workspaceMsg}
                  </Alert>
                )}
              </Stack>
            ),
          },
          {
            id: "services",
            label: "Service Features",
            content: (
              <Stack spacing={2} maxWidth={560}>
                <Typography variant="body2" color="text.secondary">
                  Feature flags default off so existing inventory tenants are unchanged.
                  Enable only what this workspace needs.
                </Typography>
                <FormControlLabel
                  control={
                    <Switch
                      checked={servicesForm.catalog}
                      onChange={(e) => setServicesForm({ ...servicesForm, catalog: e.target.checked })}
                    />
                  }
                  label="Service catalog (storable vs service products)"
                />
                <FormControlLabel
                  control={
                    <Switch
                      checked={servicesForm.job_cards}
                      onChange={(e) => setServicesForm({ ...servicesForm, job_cards: e.target.checked })}
                    />
                  }
                  label="Job cards / work orders"
                />
                <FormControlLabel
                  disabled
                  control={<Switch checked={false} />}
                  label="Appointments (coming soon)"
                />
                <FormControlLabel
                  disabled
                  control={<Switch checked={false} />}
                  label="Service contracts (coming soon)"
                />
                <Button
                  variant="contained"
                  onClick={async () => {
                    try {
                      const data = await saveServicesFlags(servicesForm);
                      setServicesForm((prev) => ({ ...prev, ...data }));
                      qc.invalidateQueries({ queryKey: ["settings", "services"] });
                      setServicesMsg("Service feature flags saved.");
                    } catch (e) {
                      setServicesMsg(apiErrorMessage(e));
                    }
                  }}
                >
                  Save service flags
                </Button>
                {servicesMsg && (
                  <Alert
                    severity={servicesMsg.includes("saved") ? "success" : "error"}
                    onClose={() => setServicesMsg("")}
                  >
                    {servicesMsg}
                  </Alert>
                )}
              </Stack>
            ),
          },
          {
            id: "platform",
            label: "Business Platform",
            content: <PlatformStudio />,
          },
        ]
      : []),
    {
      id: "security",
      label: "Security",
      content: (
        <Stack spacing={3} maxWidth={560}>
          <Stack spacing={2}>
            <Alert severity="info">
              MFA: {(mfaQ.data as { enabled?: boolean })?.enabled ? "Enabled" : "Disabled"}
            </Alert>
            {!(mfaQ.data as { enabled?: boolean })?.enabled ? (
              <>
                <Button variant="outlined" onClick={enrollMfa}>Begin MFA enrollment</Button>
                {mfaSecret && <Typography variant="body2" sx={{ fontFamily: "monospace" }}>Secret: {mfaSecret}</Typography>}
                {mfaUri && <Typography variant="caption" sx={{ wordBreak: "break-all" }}>{mfaUri}</Typography>}
                <TextField label="Verification code" value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} />
                <Button variant="contained" onClick={verifyMfa}>Verify & enable MFA</Button>
              </>
            ) : (
              <>
                <Typography variant="body2" color="success.main">Two-factor authentication is enabled.</Typography>
                <TextField label="Password" type="password" value={mfaDisablePw} onChange={(e) => setMfaDisablePw(e.target.value)} />
                <TextField label="Authenticator code" value={mfaDisableCode} onChange={(e) => setMfaDisableCode(e.target.value)} />
                <Button variant="outlined" color="warning" onClick={handleDisableMfa}>Disable MFA</Button>
              </>
            )}
          </Stack>
          <Stack spacing={2}>
            <Typography variant="subtitle1" fontWeight={700}>Change password</Typography>
            <TextField label="Current password" type="password" value={pwForm.old} onChange={(e) => setPwForm({ ...pwForm, old: e.target.value })} />
            <TextField label="New password" type="password" value={pwForm.new} onChange={(e) => setPwForm({ ...pwForm, new: e.target.value })} />
            <TextField label="Confirm new password" type="password" value={pwForm.confirm} onChange={(e) => setPwForm({ ...pwForm, confirm: e.target.value })} />
            <Button variant="contained" color="warning" onClick={changePassword}>Change password</Button>
          </Stack>
          {mfaMsg && <Alert severity={mfaMsg.includes("success") || mfaMsg.includes("enabled") || mfaMsg.includes("disabled") ? "success" : "info"}>{mfaMsg}</Alert>}
        </Stack>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Admin Portal"
        subtitle="Manage your workspace and admin controls"
      />
      <SectionTabs tabs={tabs} />
    </div>
  );
}
