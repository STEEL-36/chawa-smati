import { useQuery } from "@tanstack/react-query";
import { Box, Card, CardContent, Grid, Typography } from "@mui/material";
import { fetchPlatformDashboard } from "@/services/platformApi";

export default function PlatformDashboardPage() {
  const { data, isLoading } = useQuery({ queryKey: ["platform", "dashboard"], queryFn: fetchPlatformDashboard });

  if (isLoading) return <Typography>Loading…</Typography>;

  const tenants = (data as { tenants?: Record<string, number> })?.tenants || {};
  const users = (data as { users?: { total?: number } })?.users || {};

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>Platform Dashboard</Typography>
      <Grid container spacing={2}>
        {[
          ["Total tenants", tenants.total],
          ["Active", tenants.active],
          ["Trial", tenants.trial],
          ["Suspended", tenants.suspended],
          ["Total users", users.total],
        ].map(([label, value]) => (
          <Grid item xs={12} sm={6} md={4} key={String(label)}>
            <Card><CardContent>
              <Typography variant="body2" color="text.secondary">{label}</Typography>
              <Typography variant="h4">{value ?? 0}</Typography>
            </CardContent></Card>
          </Grid>
        ))}
      </Grid>
    </Box>
  );
}
