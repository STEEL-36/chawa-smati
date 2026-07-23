import { Card, CardContent, Typography } from "@mui/material";

interface StatCardProps {
  label: string;
  value: string | number;
  hint?: string;
  color?: "default" | "success" | "warning" | "error";
}

export default function StatCard({ label, value, hint, color = "default" }: StatCardProps) {
  const accent =
    color === "success"
      ? "success.main"
      : color === "warning"
        ? "warning.main"
        : color === "error"
          ? "error.main"
          : "text.primary";
  return (
    <Card sx={{ height: "100%" }}>
      <CardContent>
        <Typography variant="body2" color="text.secondary">
          {label}
        </Typography>
        <Typography variant="h4" sx={{ color: accent, fontWeight: 600 }}>
          {value}
        </Typography>
        {hint && (
          <Typography variant="caption" color="text.secondary">
            {hint}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
}
