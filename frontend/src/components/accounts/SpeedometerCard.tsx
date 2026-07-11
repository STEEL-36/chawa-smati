import { Box, Card, CardContent, Typography } from "@mui/material";

interface SpeedometerCardProps {
  label: string;
  value: number;
  color: string;
  format?: (n: number) => string;
  /** Scale gauge relative to this max (Flet-style). */
  base?: number;
}

export default function SpeedometerCard({ label, value, color, format, base }: SpeedometerCardProps) {
  const display = format ? format(value) : value.toLocaleString();
  const scale = base && base > 0 ? base : Math.max(Math.abs(value), 1);
  const pct = Math.min(100, Math.max(8, (Math.abs(value) / scale) * 100));

  return (
    <Card variant="outlined" sx={{ height: "100%" }}>
      <CardContent>
        <Typography variant="caption" color="text.secondary">{label}</Typography>
        <Box sx={{ position: "relative", height: 56, my: 1 }}>
          <Box
            sx={{
              position: "absolute",
              left: "10%",
              right: "10%",
              bottom: 4,
              height: 8,
              bgcolor: "action.hover",
              borderRadius: 4,
            }}
          />
          <Box
            sx={{
              position: "absolute",
              left: "10%",
              width: `${pct}%`,
              bottom: 4,
              height: 8,
              bgcolor: color,
              borderRadius: 4,
              maxWidth: "80%",
            }}
          />
        </Box>
        <Typography variant="h6" sx={{ color, fontWeight: 700 }}>{display}</Typography>
      </CardContent>
    </Card>
  );
}
