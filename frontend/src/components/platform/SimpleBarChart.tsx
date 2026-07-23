import { Box, Typography } from "@mui/material";

interface SimpleBarChartProps {
  data: { label: string; value: number }[];
  valuePrefix?: string;
  maxHeight?: number;
}

export default function SimpleBarChart({ data, valuePrefix = "", maxHeight = 120 }: SimpleBarChartProps) {
  const max = Math.max(...data.map((d) => d.value), 1);
  return (
    <Box sx={{ display: "flex", alignItems: "flex-end", gap: 1, height: maxHeight + 24 }}>
      {data.map((d) => (
        <Box key={d.label} sx={{ flex: 1, textAlign: "center" }}>
          <Box
            sx={{
              height: maxHeight,
              display: "flex",
              alignItems: "flex-end",
              justifyContent: "center",
            }}
          >
            <Box
              sx={{
                width: "70%",
                height: `${Math.max(4, (d.value / max) * maxHeight)}px`,
                bgcolor: "primary.main",
                borderRadius: "6px 6px 0 0",
                minHeight: 4,
              }}
            />
          </Box>
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.5 }}>
            {d.label}
          </Typography>
          <Typography variant="caption" fontWeight={600}>
            {valuePrefix}
            {d.value}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
