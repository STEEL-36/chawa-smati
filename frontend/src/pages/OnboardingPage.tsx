import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Alert,
  Box,
  Button,
  Card,
  CardActionArea,
  CardContent,
  CircularProgress,
  Divider,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { createWorkspace } from "@/services/auth";
import { useAuthStore } from "@/store/authStore";
import BrandLogo from "@/components/BrandLogo";

const CURRENCIES = ["USD", "TZS", "KES", "UGX", "ZAR", "NGN", "GHS", "EUR", "GBP", "INR"];
const TIMEZONES = [
  "UTC",
  "Africa/Nairobi",
  "Africa/Dar_es_Salaam",
  "Africa/Kampala",
  "Africa/Lagos",
  "Africa/Johannesburg",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Dubai",
  "Asia/Kolkata",
  "Asia/Singapore",
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
];

type WorkspaceMode = "retail" | "service" | "hybrid" | "restaurant";

const WORKSPACE_CHOICES: Array<{
  mode: WorkspaceMode;
  title: string;
  description: string;
  examples: string;
}> = [
  {
    mode: "retail",
    title: "Retail / Wholesale",
    description: "Businesses that primarily sell physical products.",
    examples: "Supermarket, Hardware, Pharmacy, Electronics, Clothing",
  },
  {
    mode: "service",
    title: "Service Business",
    description: "Businesses that primarily provide services.",
    examples: "Hospital, Salon, Consultancy, Garage, Law Firm, ISP",
  },
  {
    mode: "hybrid",
    title: "Hybrid Business",
    description: "Businesses that sell products AND services.",
    examples: "Garage with parts, Salon with cosmetics, Printing shop",
  },
  {
    mode: "restaurant",
    title: "Restaurant / Food",
    description: "Food service with Restaurant Ops (tables, kitchen, floor).",
    examples: "Restaurant, Café, Food service",
  },
];

const INDUSTRIES: Array<{ value: string; label: string }> = [
  { value: "garage", label: "Garage" },
  { value: "hospital", label: "Hospital" },
  { value: "dental_clinic", label: "Dental Clinic" },
  { value: "medical_laboratory", label: "Medical Laboratory" },
  { value: "salon", label: "Salon" },
  { value: "spa", label: "Spa" },
  { value: "software_company", label: "Software Company" },
  { value: "marketing_agency", label: "Marketing Agency" },
  { value: "accounting_firm", label: "Accounting Firm" },
  { value: "law_firm", label: "Law Firm" },
  { value: "construction", label: "Construction" },
  { value: "cleaning_company", label: "Cleaning Company" },
  { value: "telecommunications_isp", label: "Telecommunications / ISP" },
  { value: "printing_branding", label: "Printing & Branding" },
  { value: "photography", label: "Photography" },
  { value: "hotel", label: "Hotel" },
  { value: "education", label: "Education" },
  { value: "consultancy", label: "Consultancy" },
  { value: "maintenance", label: "Maintenance" },
  { value: "other", label: "Other" },
];

function businessTypeFor(mode: WorkspaceMode): string {
  if (mode === "restaurant") return "Restaurant / Food";
  if (mode === "retail") return "Retail";
  if (mode === "service" || mode === "hybrid") return "Services";
  return "Other";
}

function StepDot({ n, label, active }: { n: number; label: string; active?: boolean }) {
  return (
    <Stack direction="row" spacing={0.75} alignItems="center">
      <Box
        sx={{
          width: 26,
          height: 26,
          borderRadius: "50%",
          display: "grid",
          placeItems: "center",
          bgcolor: active ? "primary.main" : "action.hover",
          color: active ? "primary.contrastText" : "text.primary",
          fontSize: 11,
          fontWeight: 700,
        }}
      >
        {n}
      </Box>
      <Typography
        variant="caption"
        sx={{ color: active ? "primary.main" : "text.secondary", fontWeight: active ? 700 : 400 }}
      >
        {label}
      </Typography>
    </Stack>
  );
}

export default function OnboardingPage() {
  const navigate = useNavigate();
  const loadMe = useAuthStore((s) => s.loadMe);
  const user = useAuthStore((s) => s.user);
  const firstName = String(user?.full_name || "there").split(" ")[0];
  const [step, setStep] = useState<"workspace" | "details">("workspace");
  const [workspaceMode, setWorkspaceMode] = useState<WorkspaceMode | "">("");
  const [industry, setIndustry] = useState("");
  const [form, setForm] = useState({
    business_name: "",
    currency: "",
    timezone: "UTC",
    vat_percent: 16,
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const needsIndustry = workspaceMode === "service" || workspaceMode === "hybrid";

  const runCreate = async (payload: Record<string, unknown>) => {
    setLoading(true);
    setError("");
    try {
      await createWorkspace(payload);
      await loadMe();
      navigate("/app/dashboard");
    } catch (err: unknown) {
      setError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Could not create workspace",
      );
    } finally {
      setLoading(false);
    }
  };

  const continueFromWorkspace = () => {
    if (!workspaceMode) {
      setError("Please choose your workspace.");
      return;
    }
    if (needsIndustry && !industry) {
      setError("Please select the type of service business you operate.");
      return;
    }
    setError("");
    setStep("details");
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.business_name.trim()) {
      setError("Workspace name is required.");
      return;
    }
    if (!form.currency) {
      setError("Please select a currency.");
      return;
    }
    if (!workspaceMode) {
      setError("Please choose your workspace.");
      return;
    }
    const payload: Record<string, unknown> = {
      business_name: form.business_name.trim(),
      business_type: businessTypeFor(workspaceMode),
      currency: form.currency,
      timezone: form.timezone || "UTC",
      vat_percent: form.vat_percent,
    };
    // Restaurant keeps legacy business_type path — do not write adaptive workspace mode.
    if (workspaceMode !== "restaurant") {
      payload.workspace_mode = workspaceMode;
      if (needsIndustry) payload.industry = industry;
    }
    await runCreate(payload);
  };

  const quickWorkspace = async () => {
    await runCreate({
      business_name: form.business_name.trim() || "My workspace",
      business_type: "Other",
      currency: "USD",
      timezone: form.timezone || "UTC",
      vat_percent: 16,
      // Explicit retail so new React quick-path still gets a workspace record;
      // identical services.* flags to legacy (all off).
      workspace_mode: "retail",
    });
  };

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        p: 2,
        bgcolor: "background.default",
      }}
    >
      <Card sx={{ width: "100%", maxWidth: step === "workspace" ? 640 : 480, borderRadius: 4 }}>
        <CardContent sx={{ p: 4 }}>
          <Stack direction="row" spacing={1.5} justifyContent="center" alignItems="center" sx={{ mb: 2 }} flexWrap="wrap">
            <StepDot n={1} label="Account" />
            <Box sx={{ width: 20, height: 2, bgcolor: "divider" }} />
            <StepDot n={2} label="Workspace" active />
            <Box sx={{ width: 20, height: 2, bgcolor: "divider" }} />
            <StepDot n={3} label="Done" />
          </Stack>

          <Divider sx={{ mb: 2 }} />

          <Stack alignItems="center" spacing={0.75} sx={{ mb: 2 }}>
            <BrandLogo width={136} height={38} link={false} />
            <Typography variant="h5" sx={{ fontWeight: 600, fontSize: 20, textAlign: "center" }}>
              {step === "workspace" ? "Choose Your Workspace" : "Configure your workspace profile"}
            </Typography>
            <Typography variant="body2" color="text.secondary" textAlign="center" sx={{ fontSize: 13 }}>
              Welcome, {firstName}.
              <br />
              {step === "workspace"
                ? "This only applies to new workspaces. Existing customers keep their current setup."
                : "Provide core details for TibaERP to initialize your workspace."}
            </Typography>
          </Stack>

          <Divider sx={{ mb: 2 }} />

          {error && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {error}
            </Alert>
          )}

          {step === "workspace" ? (
            <Stack spacing={1.5}>
              {WORKSPACE_CHOICES.map((c) => {
                const selected = workspaceMode === c.mode;
                return (
                  <Card
                    key={c.mode}
                    variant="outlined"
                    sx={{
                      borderColor: selected ? "primary.main" : "divider",
                      borderWidth: selected ? 2 : 1,
                      bgcolor: selected ? "action.selected" : "background.paper",
                    }}
                  >
                    <CardActionArea
                      onClick={() => {
                        setWorkspaceMode(c.mode);
                        if (c.mode !== "service" && c.mode !== "hybrid") setIndustry("");
                        setError("");
                      }}
                    >
                      <CardContent sx={{ py: 1.5, "&:last-child": { pb: 1.5 } }}>
                        <Typography fontWeight={700} fontSize={15}>{c.title}</Typography>
                        <Typography variant="body2" color="text.secondary" sx={{ mt: 0.25 }}>
                          {c.description}
                        </Typography>
                        <Typography variant="caption" color="text.secondary">
                          Examples: {c.examples}
                        </Typography>
                      </CardContent>
                    </CardActionArea>
                  </Card>
                );
              })}
              {needsIndustry && (
                <TextField
                  select
                  label="What type of service business do you operate?"
                  value={industry}
                  onChange={(e) => setIndustry(e.target.value)}
                  fullWidth
                  size="small"
                >
                  {INDUSTRIES.map((i) => (
                    <MenuItem key={i.value} value={i.value}>{i.label}</MenuItem>
                  ))}
                </TextField>
              )}
              <Button variant="contained" size="large" onClick={continueFromWorkspace} fullWidth>
                Continue
              </Button>
              <Button
                type="button"
                variant="text"
                size="small"
                disabled={loading}
                onClick={quickWorkspace}
                sx={{ color: "text.secondary" }}
              >
                Use default workspace configuration
              </Button>
            </Stack>
          ) : (
            <Stack component="form" spacing={1.5} onSubmit={submit}>
              <TextField
                label="Workspace Name"
                placeholder="e.g. Amina Retail Shop"
                value={form.business_name}
                onChange={(e) => setForm({ ...form, business_name: e.target.value })}
                fullWidth
                size="small"
              />
              <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5}>
                <TextField
                  select
                  label="Currency"
                  value={form.currency}
                  onChange={(e) => setForm({ ...form, currency: e.target.value })}
                  fullWidth
                  size="small"
                >
                  {CURRENCIES.map((c) => (
                    <MenuItem key={c} value={c}>{c}</MenuItem>
                  ))}
                </TextField>
                <TextField
                  select
                  label="Timezone"
                  value={form.timezone}
                  onChange={(e) => setForm({ ...form, timezone: e.target.value })}
                  fullWidth
                  size="small"
                >
                  {TIMEZONES.map((tz) => (
                    <MenuItem key={tz} value={tz}>{tz}</MenuItem>
                  ))}
                </TextField>
              </Stack>
              <TextField
                type="number"
                label="Default VAT %"
                value={form.vat_percent}
                onChange={(e) => setForm({ ...form, vat_percent: Number(e.target.value) })}
                fullWidth
                size="small"
              />
              <Button type="submit" variant="contained" size="large" disabled={loading} fullWidth>
                {loading ? <CircularProgress size={22} color="inherit" /> : "Complete Setup"}
              </Button>
              <Button type="button" variant="text" size="small" disabled={loading} onClick={() => setStep("workspace")}>
                Back
              </Button>
            </Stack>
          )}
        </CardContent>
      </Card>
    </Box>
  );
}
