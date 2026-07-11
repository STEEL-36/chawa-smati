import { useState } from "react";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import { Alert, Box, Button, Card, CardContent, CircularProgress, Stack, TextField, Typography } from "@mui/material";
import { platformLogin } from "@/services/platformApi";
import { usePlatformAuthStore } from "@/store/platformAuthStore";
import BrandLogo from "@/components/BrandLogo";

export default function PlatformLoginPage() {
  const navigate = useNavigate();
  const loadMe = usePlatformAuthStore((s) => s.loadMe);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfa, setMfa] = useState("");
  const [error, setError] = useState("");
  const [showMfa, setShowMfa] = useState(false);
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      await platformLogin({ email, password, mfa_code: mfa });
      await loadMe();
      navigate("/platform/dashboard");
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || "Login failed";
      if (String(msg).toLowerCase().includes("mfa")) setShowMfa(true);
      setError(String(msg));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center", p: 2 }}>
      <Card sx={{ width: "100%", maxWidth: 400, borderRadius: 4 }}>
        <CardContent sx={{ p: 3.5 }}>
          <Stack alignItems="center" spacing={1} sx={{ mb: 2 }}>
            <BrandLogo width={128} height={36} />
            <Typography variant="h5" fontWeight={600}>Platform Control</Typography>
            <Typography variant="body2" color="text.secondary">Software owner sign in</Typography>
          </Stack>
          {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
          <form onSubmit={submit}>
            <Stack spacing={2}>
              <TextField label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required fullWidth />
              <TextField label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required fullWidth />
              {showMfa && (
                <TextField label="MFA code" value={mfa} onChange={(e) => setMfa(e.target.value)} fullWidth />
              )}
              <Button type="submit" variant="contained" disabled={loading} fullWidth>
                {loading ? <CircularProgress size={22} /> : "Sign in"}
              </Button>
            </Stack>
          </form>
          <Button component={RouterLink} to="/login" size="small" sx={{ mt: 2 }}>
            Tenant workspace login
          </Button>
        </CardContent>
      </Card>
    </Box>
  );
}
