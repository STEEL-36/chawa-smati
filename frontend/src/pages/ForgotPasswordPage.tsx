import { useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import {
  Alert, Box, Button, Card, CardContent, Link, Stack, TextField, Typography,
} from "@mui/material";
import { forgotPassword } from "@/services/auth";
import { apiErrorMessage } from "@/utils/format";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [error, setError] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setMessage("");
    setResetToken("");
    try {
      const data = await forgotPassword(email);
      setMessage(data.message);
      if (data.reset_token) setResetToken(data.reset_token);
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
            Reset password
          </Typography>
          <Typography color="text.secondary" sx={{ mb: 2 }}>
            Enter your email and we will send a reset link if the account exists.
          </Typography>
          {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
          {message && <Alert severity="success" sx={{ mb: 2 }}>{message}</Alert>}
          {resetToken && (
            <Alert severity="info" sx={{ mb: 2 }}>
              Dev reset token:{" "}
              <Link component={RouterLink} to={`/reset-password?token=${encodeURIComponent(resetToken)}`}>
                use this link
              </Link>
            </Alert>
          )}
          <Stack component="form" spacing={2} onSubmit={submit}>
            <TextField label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required fullWidth />
            <Button type="submit" variant="contained" size="large" disabled={loading}>
              {loading ? "Sending…" : "Send reset link"}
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
