import { Card, CardContent, Stack, Typography } from "@mui/material";
import { ReactNode } from "react";

interface SummaryCardProps {
  title: string;
  amount: number;
  subtitle: string;
  color: string;
  icon?: ReactNode;
  format?: (n: number) => string;
}

export default function SummaryCard({ title, amount, subtitle, color, icon, format }: SummaryCardProps) {
  const display = format ? format(amount) : amount.toLocaleString();
  return (
    <Card variant="outlined" sx={{ height: "100%" }}>
      <CardContent>
        <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1 }}>
          {icon}
          <Typography variant="subtitle2">{title}</Typography>
        </Stack>
        <Typography variant="h5" sx={{ color, fontWeight: 700 }}>{display}</Typography>
        <Typography variant="caption" color="text.secondary">{subtitle}</Typography>
      </CardContent>
    </Card>
  );
}
