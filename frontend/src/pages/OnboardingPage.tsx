import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Alert,
  Box,
  Button,
  Card,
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

/** Mirrors ui/auth_views.py build_onboarding. */
const BUSINESS_TYPES = [
  "Retail",
  "Wholesale",
  "Restaurant / Food",
  "Services",
  "Manufacturing",
  "Freelance",
  "Other",
];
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
  const [form, setForm] = useState({
    business_name: "",
    business_type: "",
    currency: "",
    timezone: "UTC",
    vat_percent: 16,
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const runCreate = async (payload: typeof form) => {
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

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.business_name.trim()) {
      setError("Workspace name is required.");
      return;
    }
    if (!form.business_type) {
      setError("Please select a workspace type.");
      return;
    }
    if (!form.currency) {
      setError("Please select a currency.");
      return;
    }
    await runCreate(form);
  };

  const quickWorkspace = async () => {
    await runCreate({
      business_name: form.business_name.trim() || "My workspace",
      business_type: "Other",
      currency: "USD",
      timezone: form.timezone || "UTC",
      vat_percent: 16,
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
      <Card sx={{ width: "100%", maxWidth: 480, borderRadius: 4 }}>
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
              Configure your workspace profile
            </Typography>
            <Typography variant="body2" color="text.secondary" textAlign="center" sx={{ fontSize: 13 }}>
              Welcome, {firstName}.
              <br />
              Provide core details for Chawa Smati to initialize your workspace.
            </Typography>
          </Stack>

          <Divider sx={{ mb: 2 }} />

          {error && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {error}
            </Alert>
          )}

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
                label="Workspace Type"
                value={form.business_type}
                onChange={(e) => setForm({ ...form, business_type: e.target.value })}
                fullWidth
                size="small"
              >
                {BUSINESS_TYPES.map((t) => (
                  <MenuItem key={t} value={t}>
                    {t}
                  </MenuItem>
                ))}
              </TextField>
              <TextField
                select
                label="Currency"
                value={form.currency}
                onChange={(e) => setForm({ ...form, currency: e.target.value })}
                fullWidth
                size="small"
              >
                {CURRENCIES.map((c) => (
                  <MenuItem key={c} value={c}>
                    {c}
                  </MenuItem>
                ))}
              </TextField>
            </Stack>
            <TextField
              select
              label="Timezone"
              value={form.timezone}
              onChange={(e) => setForm({ ...form, timezone: e.target.value })}
              fullWidth
              size="small"
            >
              {TIMEZONES.map((tz) => (
                <MenuItem key={tz} value={tz}>
                  {tz}
                </MenuItem>
              ))}
            </TextField>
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
        </CardContent>
      </Card>
    </Box>
  );
}
