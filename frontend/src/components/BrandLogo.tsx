import { Box, BoxProps } from "@mui/material";
import { Link as RouterLink } from "react-router-dom";

/** Flet `ui/brand_mark.py` brand_logo — system wordmark at /assets/chawa_smati_logo.png */
export const SYSTEM_LOGO_URL = "/assets/chawa_smati_logo.png";

type BrandLogoProps = {
  width?: number;
  height?: number;
  /** Set false to render without a link (e.g. onboarding card). */
  link?: boolean;
  alt?: string;
  sx?: BoxProps["sx"];
};

export default function BrandLogo({
  width = 132,
  height = 36,
  link = true,
  alt = "Chawa Smati",
  sx,
}: BrandLogoProps) {
  const img = (
    <Box
      component="img"
      src={SYSTEM_LOGO_URL}
      alt={alt}
      sx={{
        width,
        height,
        objectFit: "contain",
        display: "block",
        ...((sx as object) || {}),
      }}
    />
  );
  if (!link) return img;
  return (
    <Box
      component={RouterLink}
      to="/"
      aria-label={alt}
      sx={{ display: "inline-flex", lineHeight: 0, textDecoration: "none" }}
    >
      {img}
    </Box>
  );
}
