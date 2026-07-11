import { Box, Typography } from "@mui/material";

interface SparklineBarsProps {
  labels: string[];
  revenue: number[];
  expenses: number[];
  height?: number;
}

export default function SparklineBars({ labels, revenue, expenses, height = 160 }: SparklineBarsProps) {
  const max = Math.max(1, ...revenue, ...expenses);
  return (
    <Box>
      <Box sx={{ display: "flex", alignItems: "flex-end", gap: 0.5, height, px: 1 }}>
        {labels.map((label, i) => (
          <Box key={label + i} sx={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 0.25 }}>
            <Box sx={{ display: "flex", gap: "2px", alignItems: "flex-end", width: "100%", height: height - 24 }}>
              <Box
                sx={{
                  flex: 1,
                  bgcolor: "primary.main",
                  borderRadius: "4px 4px 0 0",
                  height: `${(revenue[i] / max) * 100}%`,
                  minHeight: revenue[i] > 0 ? 4 : 0,
                }}
                title={`Revenue: ${revenue[i]}`}
              />
              <Box
                sx={{
                  flex: 1,
                  bgcolor: "warning.main",
                  borderRadius: "4px 4px 0 0",
                  height: `${(expenses[i] / max) * 100}%`,
                  minHeight: expenses[i] > 0 ? 4 : 0,
                }}
                title={`Expenses: ${expenses[i]}`}
              />
            </Box>
            <Typography variant="caption" color="text.secondary" sx={{ fontSize: 9, textAlign: "center" }}>
              {label}
            </Typography>
          </Box>
        ))}
      </Box>
      <Box sx={{ display: "flex", gap: 2, mt: 1, px: 1 }}>
        <Typography variant="caption" color="primary.main">■ Revenue</Typography>
        <Typography variant="caption" color="warning.main">■ Expenses</Typography>
      </Box>
    </Box>
  );
}
