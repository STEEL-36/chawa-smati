import { Box, Stack, Typography } from "@mui/material";
import { formatMoney } from "@/utils/format";

const BUCKETS = ["0-30", "31-60", "61-90", "90+"];

interface AgingCompareProps {
  ar: Record<string, number>;
  ap: Record<string, number>;
}

export default function AgingCompare({ ar, ap }: AgingCompareProps) {
  const max = Math.max(
    ...BUCKETS.map((b) => Math.max(ar[b] ?? 0, ap[b] ?? 0)),
    1,
  );

  return (
    <Box>
      <Typography variant="subtitle2" sx={{ mb: 1 }}>Aging graph (receivables vs payables)</Typography>
      <Stack spacing={1.5}>
        {BUCKETS.map((bucket) => {
          const arVal = ar[bucket] ?? 0;
          const apVal = ap[bucket] ?? 0;
          return (
            <Box key={bucket}>
              <Typography variant="caption" color="text.secondary">{bucket} days</Typography>
              <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 0.5 }}>
                <Typography variant="caption" sx={{ width: 28 }}>AR</Typography>
                <Box sx={{ flex: 1, bgcolor: "action.hover", borderRadius: 1, height: 8 }}>
                  <Box sx={{ width: `${(arVal / max) * 100}%`, bgcolor: "#2e7d32", height: 8, borderRadius: 1, minWidth: arVal ? 4 : 0 }} />
                </Box>
                <Typography variant="caption" sx={{ width: 88, textAlign: "right" }}>{formatMoney(arVal)}</Typography>
              </Stack>
              <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 0.5 }}>
                <Typography variant="caption" sx={{ width: 28 }}>AP</Typography>
                <Box sx={{ flex: 1, bgcolor: "action.hover", borderRadius: 1, height: 8 }}>
                  <Box sx={{ width: `${(apVal / max) * 100}%`, bgcolor: "#d32f2f", height: 8, borderRadius: 1, minWidth: apVal ? 4 : 0 }} />
                </Box>
                <Typography variant="caption" sx={{ width: 88, textAlign: "right" }}>{formatMoney(apVal)}</Typography>
              </Stack>
            </Box>
          );
        })}
      </Stack>
      <Typography variant="caption" color="text.secondary" sx={{ mt: 1, display: "block" }}>
        X-axis: aging buckets (days) · bar width indicates relative amount
      </Typography>
    </Box>
  );
}
