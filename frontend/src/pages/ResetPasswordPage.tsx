import { useState } from "react";
import { Link as RouterLink, useNavigate, useSearchParams } from "react-router-dom";
import {
  Alert, Box, Button, Card, CardContent, Link, Stack, TextField, Typography,
} from "@mui/material";
import { resetPassword } from "@/services/auth";
import { apiErrorMessage } from "@/utils/format";

export default function ResetPasswordPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [token, setToken] = useState(params.get("token") ?? "");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password !== confirm) {
      setError("Passwords do not match");
      return;
    }
    setLoading(true);
    setError("");
    try {
      await resetPassword({ token, password, confirm });
      navigate("/login");
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center", p: 2 }}>
      <Card sx={{ width: "100%", maxWidth: 420 }}>
        <CardContent>
          <Typography variant="h5" fontWeight={700} color="primary" gutterBottom>
            Choose new password
          </Typography>
          {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
          <Stack component="form" spacing={2} onSubmit={submit}>
            <TextField label="Reset token" value={token} onChange={(e) => setToken(e.target.value)} required fullWidth />
            <TextField label="New password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required fullWidth />
            <TextField label="Confirm password" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required fullWidth />
            <Button type="submit" variant="contained" size="large" disabled={loading || !token.trim()}>
              {loading ? "Saving…" : "Update password"}
            </Button>
          </Stack>
          <Typography sx={{ mt: 2 }} variant="body2">
            <Link component={RouterLink} to="/login">Back to sign in</Link>
          </Typography>
        </CardContent>
      </Card>
    </Box>
  );
}
