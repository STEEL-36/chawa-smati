import { useState } from "react";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Divider,
  Link,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import LoginOutlinedIcon from "@mui/icons-material/LoginOutlined";
import { login } from "@/services/auth";
import { useAuthStore } from "@/store/authStore";
import BrandLogo from "@/components/BrandLogo";

/** Mirrors ui/auth_views.py build_login — same labels and MFA reveal behavior. */
export default function LoginPage() {
  const navigate = useNavigate();
  const loadMe = useAuthStore((s) => s.loadMe);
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
      const data = await login({ email, password, mfa_code: mfa });
      await loadMe();
      if (data.requires_onboarding) navigate("/onboarding");
      else navigate("/app/dashboard");
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Login failed";
      const text = String(msg);
      if (text.toLowerCase().includes("mfa")) setShowMfa(true);
      setError(text);
    } finally {
      setLoading(false);
    }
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
      <Card sx={{ width: "100%", maxWidth: 380, borderRadius: 4 }}>
        <CardContent sx={{ p: 3.5 }}>
          <Button
            component={RouterLink}
            to="/"
            size="small"
            sx={{ color: "text.secondary", mb: 1, px: 0 }}
          >
            ← Back to landing
          </Button>

          <Stack alignItems="center" spacing={0.5} sx={{ mb: 2 }}>
            <BrandLogo width={128} height={36} />
            <Typography variant="h5" sx={{ fontWeight: 600, fontSize: 22, textAlign: "center" }}>
              Welcome back
            </Typography>
            <Typography variant="body2" color="text.secondary" textAlign="center">
              Sign in to your TibaERP workspace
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
              label="Email Address"
              placeholder="you@example.com"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              fullWidth
              size="small"
            />
            <TextField
              label="Password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              fullWidth
              size="small"
            />
            {showMfa && (
              <TextField
                label="Authenticator code"
                placeholder="6-digit code (if enabled)"
                value={mfa}
                onChange={(e) => setMfa(e.target.value)}
                fullWidth
                size="small"
              />
            )}
            {loading && (
              <Box sx={{ display: "flex", justifyContent: "center" }}>
                <CircularProgress size={18} />
              </Box>
            )}
            <Button
              type="submit"
              variant="contained"
              disabled={loading}
              startIcon={<LoginOutlinedIcon />}
              fullWidth
            >
              Sign In
            </Button>
          </Stack>

          <Stack direction="row" spacing={0.5} justifyContent="center" sx={{ mt: 2 }} flexWrap="wrap">
            <Typography variant="body2" color="text.secondary">
              No account yet?
            </Typography>
            <Link component={RouterLink} to="/register" underline="hover" variant="body2">
              Start Free Trial
            </Link>
          </Stack>

          <Divider sx={{ my: 2 }} />

          <Stack spacing={1} alignItems="center">
            <Typography variant="body2" color="text.secondary" textAlign="center">
              Software owner / platform operator?
            </Typography>
            <Button
              component={RouterLink}
              to="/platform/login"
              variant="outlined"
              size="small"
              fullWidth
            >
              Platform operator sign in
            </Button>
          </Stack>
        </CardContent>
      </Card>
    </Box>
  );
}
