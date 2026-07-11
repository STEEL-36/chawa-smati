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
import PersonAddOutlinedIcon from "@mui/icons-material/PersonAddOutlined";
import { register } from "@/services/auth";
import BrandLogo from "@/components/BrandLogo";

/** Mirrors ui/auth_views.py build_register. */
export default function RegisterPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    confirm: "",
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      await register(form);
      navigate("/onboarding");
    } catch (err: unknown) {
      setError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Registration failed",
      );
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
      <Card sx={{ width: "100%", maxWidth: 400, borderRadius: 4 }}>
        <CardContent sx={{ p: 3 }}>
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
            <Typography variant="h5" sx={{ fontWeight: 600, fontSize: 20, textAlign: "center" }}>
              Create your workspace account
            </Typography>
            <Typography variant="body2" color="text.secondary" textAlign="center" sx={{ fontSize: 12 }}>
              Set up secure access to Chawa Smati
            </Typography>
          </Stack>

          <Divider sx={{ mb: 2 }} />

          {error && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {error}
            </Alert>
          )}

          <Stack component="form" spacing={1.25} onSubmit={submit}>
            <TextField
              label="Full Name"
              placeholder="Jane Doe"
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              required
              fullWidth
              size="small"
            />
            <TextField
              label="Email Address"
              placeholder="you@example.com"
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              required
              fullWidth
              size="small"
            />
            <TextField
              label="Password"
              placeholder="8+ chars, upper/lower, number, symbol"
              type="password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              required
              fullWidth
              size="small"
            />
            <TextField
              label="Confirm Password"
              placeholder="Repeat your password"
              type="password"
              value={form.confirm}
              onChange={(e) => setForm({ ...form, confirm: e.target.value })}
              required
              fullWidth
              size="small"
            />
            <Typography variant="caption" color="text.secondary">
              Password rules: 8+ chars, uppercase, lowercase, number, special character.
            </Typography>
            {loading && (
              <Box sx={{ display: "flex", justifyContent: "center" }}>
                <CircularProgress size={18} />
              </Box>
            )}
            <Button
              type="submit"
              variant="contained"
              disabled={loading}
              startIcon={<PersonAddOutlinedIcon />}
              fullWidth
            >
              Start Free Trial
            </Button>
          </Stack>

          <Stack direction="row" spacing={0.5} justifyContent="center" sx={{ mt: 2 }} flexWrap="wrap">
            <Typography variant="body2" color="text.secondary">
              Already have access?
            </Typography>
            <Link component={RouterLink} to="/login" underline="hover" variant="body2">
              Sign In
            </Link>
          </Stack>
        </CardContent>
      </Card>
    </Box>
  );
}
