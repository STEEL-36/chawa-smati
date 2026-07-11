import { Box, Paper, Typography } from "@mui/material";
import { formatMoney } from "@/utils/format";

interface BusinessPulseProps {
  revenue: number;
  expenses: number;
  net: number;
  margin: number;
  salesCount: number;
  expenseCount: number;
}

export default function BusinessPulse({
  revenue, expenses, net, margin, salesCount, expenseCount,
}: BusinessPulseProps) {
  return (
    <Paper sx={{ p: 2, bgcolor: "primary.main", color: "primary.contrastText" }}>
      <Typography variant="overline" sx={{ opacity: 0.85 }}>Business pulse</Typography>
      <Typography variant="h5" fontWeight={700}>{formatMoney(net)} net</Typography>
      <Box sx={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 1, mt: 1 }}>
        <Box>
          <Typography variant="caption" sx={{ opacity: 0.8 }}>Revenue</Typography>
          <Typography variant="body2" fontWeight={600}>{formatMoney(revenue)}</Typography>
        </Box>
        <Box>
          <Typography variant="caption" sx={{ opacity: 0.8 }}>Expenses</Typography>
          <Typography variant="body2" fontWeight={600}>{formatMoney(expenses)}</Typography>
        </Box>
        <Box>
          <Typography variant="caption" sx={{ opacity: 0.8 }}>Margin</Typography>
          <Typography variant="body2" fontWeight={600}>{margin}%</Typography>
        </Box>
        <Box>
          <Typography variant="caption" sx={{ opacity: 0.8 }}>Activity</Typography>
          <Typography variant="body2" fontWeight={600}>{salesCount} sales · {expenseCount} expenses</Typography>
        </Box>
      </Box>
    </Paper>
  );
}
