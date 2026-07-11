import { Box, Card, CardContent, Chip, Stack, Typography } from "@mui/material";
import { contrastLabel, contrastRatio } from "@/constants/brandingPresets";

interface BrandingPreviewProps {
  brandName: string;
  tagline: string;
  accentColor: string;
  secondaryColor: string;
  dark?: boolean;
}

export default function BrandingPreview({
  brandName, tagline, accentColor, secondaryColor, dark = false,
}: BrandingPreviewProps) {
  const bg = dark ? "#1A1D27" : "#F4F6FB";
  const paper = dark ? "#252836" : "#FFFFFF";
  const text = dark ? "#E8EAED" : "#1A1D27";
  const ratio = contrastRatio(accentColor);

  return (
    <Stack spacing={2}>
      <Chip
        size="small"
        label={`Contrast on accent: ${ratio.toFixed(1)}:1 (${contrastLabel(ratio)})`}
        color={ratio >= 4.5 ? "success" : ratio >= 3 ? "warning" : "error"}
      />
      <Box sx={{ bgcolor: bg, p: 2, borderRadius: 2 }}>
        <Box sx={{ bgcolor: accentColor, color: "#fff", px: 2, py: 1, borderRadius: 1, mb: 2 }}>
          <Typography fontWeight={700}>{brandName || "Your Brand"}</Typography>
          <Typography variant="caption">{tagline || "Tagline preview"}</Typography>
        </Box>
        <Stack direction="row" spacing={2}>
          <Card sx={{ flex: 1, bgcolor: paper }}>
            <CardContent>
              <Typography variant="caption" color="text.secondary">Invoice preview</Typography>
              <Typography fontWeight={600} sx={{ color: text }}>{brandName || "Company"}</Typography>
              <Typography variant="body2" sx={{ color: text }}>INV/2026/0001 · TZS 125,000</Typography>
            </CardContent>
          </Card>
          <Card sx={{ flex: 1, bgcolor: paper }}>
            <CardContent>
              <Typography variant="caption" color="text.secondary">KPI tile</Typography>
              <Typography variant="h5" sx={{ color: secondaryColor }}>TZS 2.4M</Typography>
              <Typography variant="body2" sx={{ color: text }}>Revenue</Typography>
            </CardContent>
          </Card>
        </Stack>
      </Box>
    </Stack>
  );
}
