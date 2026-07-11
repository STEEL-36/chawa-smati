import { Card, CardContent, Typography, Box } from "@mui/material";

interface KpiCardProps {
  label: string;
  value: string;
  hint?: string;
  color?: string;
}

export default function KpiCard({ label, value, hint, color = "primary.main" }: KpiCardProps) {
  return (
    <Card sx={{ height: "100%" }}>
      <CardContent>
        <Typography variant="body2" color="text.secondary" gutterBottom>
          {label}
        </Typography>
        <Typography variant="h5" fontWeight={700} color={color}>
          {value}
        </Typography>
        {hint && (
          <Typography variant="caption" color="text.secondary" sx={{ mt: 1, display: "block" }}>
            {hint}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
}

interface KpiGridProps {
  items: KpiCardProps[];
}

export function KpiGrid({ items }: KpiGridProps) {
  return (
    <Box
      sx={{
        display: "grid",
        gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr", lg: "repeat(4, 1fr)" },
        gap: 2,
        mb: 3,
      }}
    >
      {items.map((item) => (
        <KpiCard key={item.label} {...item} />
      ))}
    </Box>
  );
}
