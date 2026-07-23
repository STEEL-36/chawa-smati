import { Alert, CircularProgress, Stack, Typography } from "@mui/material";

interface PlatformQueryGuardProps {
  isLoading: boolean;
  isError?: boolean;
  error?: Error | null;
  children: React.ReactNode | (() => React.ReactNode);
}

export default function PlatformQueryGuard({
  isLoading,
  isError,
  error,
  children,
}: PlatformQueryGuardProps) {
  if (isLoading) {
    return (
      <Stack direction="row" spacing={1} alignItems="center" sx={{ py: 2 }}>
        <CircularProgress size={20} />
        <Typography>Loading…</Typography>
      </Stack>
    );
  }
  if (isError) {
    const msg =
      (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      || error?.message
      || "Failed to load data. Check that the platform API is available.";
    return <Alert severity="error" sx={{ mb: 2 }}>{String(msg)}</Alert>;
  }
  return <>{typeof children === "function" ? children() : children}</>;
}
