import { Box, Stack, Typography } from "@mui/material";

interface AgingBarsProps {
  title: string;
  data: Record<string, number>;
  color: string;
}

const BUCKETS = ["0-30", "31-60", "61-90", "90+"];

export default function AgingBars({ title, data, color }: AgingBarsProps) {
  const max = Math.max(...BUCKETS.map((b) => data[b] ?? 0), 1);

  return (
    <Box>
      <Typography variant="subtitle2" sx={{ mb: 1 }}>{title}</Typography>
      <Stack spacing={1}>
        {BUCKETS.map((bucket) => {
          const val = data[bucket] ?? 0;
          const width = `${Math.round((val / max) * 100)}%`;
          return (
            <Stack key={bucket} direction="row" spacing={1} alignItems="center">
              <Typography variant="caption" sx={{ width: 48 }}>{bucket}</Typography>
              <Box sx={{ flex: 1, bgcolor: "action.hover", borderRadius: 1, height: 10 }}>
                <Box sx={{ width, bgcolor: color, height: 10, borderRadius: 1, minWidth: val > 0 ? 4 : 0 }} />
              </Box>
              <Typography variant="caption" sx={{ width: 80, textAlign: "right" }}>{val.toLocaleString()}</Typography>
            </Stack>
          );
        })}
      </Stack>
    </Box>
  );
}
