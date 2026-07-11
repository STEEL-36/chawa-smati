import { createTheme, PaletteMode, ThemeOptions } from "@mui/material/styles";

/** Flet reference tokens from ui/theme.py + utils/app_branding.py — do not redesign. */
export const brandBlue = "#2C3E9A";
export const brandOrange = "#F16E22";

export const RADIUS_SM = 8;
export const RADIUS_MD = 12;
export const RADIUS_LG = 16;
export const SHELL_SIDEBAR_WIDTH = 220;

export const light = {
  bg: "#F8FAFC",
  surface: "#FFFFFF",
  card: "#FFFFFF",
  border: "#E2E8F0",
  accent: "#F1F5F9",
  text: "#0F172A",
  muted: "#64748B",
  nav: "#FFFFFF",
  inputText: "#0F172A",
  label: "#475569",
  primary: brandBlue,
  green: "#059669",
  red: "#DC2626",
  amber: "#D97706",
  blue: "#2563EB",
  brandOrange: brandOrange,
} as const;

export const dark = {
  bg: "#09090B",
  surface: "#141416",
  card: "#18181B",
  border: "#2E2E33",
  accent: "#232326",
  text: "#F4F4F5",
  muted: "#A1A1AA",
  nav: "#0F0F10",
  inputText: "#FAFAFA",
  label: "#D4D4D8",
  primary: "#7B93E8",
  green: "#34D399",
  red: "#F87171",
  amber: "#FBBF24",
  blue: "#60A5FA",
  brandOrange: "#FF8C4A",
} as const;

export interface BrandColors {
  primary?: string;
  secondary?: string;
}

export function buildTheme(mode: PaletteMode, colors: BrandColors = {}) {
  const p = mode === "dark" ? dark : light;
  const primary = colors.primary || (mode === "dark" ? dark.primary : brandBlue);
  const secondary = colors.secondary || (mode === "dark" ? dark.brandOrange : brandOrange);

  const options: ThemeOptions = {
    palette: {
      mode,
      primary: { main: primary },
      secondary: { main: secondary },
      success: { main: p.green },
      error: { main: p.red },
      warning: { main: p.amber },
      info: { main: p.blue },
      background: {
        default: p.bg,
        paper: p.surface,
      },
      text: {
        primary: p.text,
        secondary: p.muted,
      },
      divider: p.border,
    },
    typography: {
      // Match Flet hierarchy — avoid Inter-as-brand redesign
      fontFamily: '"Segoe UI", "Roboto", "Helvetica Neue", Arial, sans-serif',
      h4: { fontWeight: 600, fontSize: "1.375rem", color: p.text },
      h5: { fontWeight: 600, fontSize: "1.125rem", color: p.text },
      h6: { fontWeight: 600, fontSize: "0.9375rem", color: p.text },
      body1: { fontSize: "0.875rem", color: p.text },
      body2: { fontSize: "0.8125rem", color: p.muted },
      caption: { fontSize: "0.6875rem", color: p.muted },
      button: { textTransform: "none", fontWeight: 600 },
    },
    shape: { borderRadius: RADIUS_MD },
    components: {
      MuiCssBaseline: {
        styleOverrides: {
          body: { backgroundColor: p.bg, color: p.text },
        },
      },
      MuiButton: {
        styleOverrides: {
          root: {
            textTransform: "none",
            fontWeight: 600,
            borderRadius: RADIUS_MD,
            height: 42,
            boxShadow: "none",
            "&:hover": { boxShadow: "none" },
          },
          contained: { elevation: 0 },
          outlined: {
            borderColor: p.border,
            backgroundColor: p.surface,
          },
        },
      },
      MuiCard: {
        styleOverrides: {
          root: {
            backgroundColor: p.card,
            border: `1px solid ${p.border}`,
            borderRadius: RADIUS_LG,
            boxShadow:
              mode === "dark"
                ? "0 2px 10px #00000080, 0 1px 1px #FFFFFF08"
                : "none",
          },
        },
      },
      MuiPaper: {
        styleOverrides: {
          root: { backgroundImage: "none" },
        },
      },
      MuiDrawer: {
        styleOverrides: {
          paper: {
            backgroundColor: p.nav,
            borderRight: `1px solid ${p.border}`,
            width: SHELL_SIDEBAR_WIDTH,
          },
        },
      },
      MuiAppBar: {
        styleOverrides: {
          root: {
            backgroundColor: p.nav,
            color: p.text,
            boxShadow: "none",
            borderBottom: `1px solid ${p.border}`,
          },
        },
      },
      MuiListItemButton: {
        styleOverrides: {
          root: {
            borderRadius: 10,
            marginLeft: 8,
            marginRight: 8,
            marginBottom: 2,
            "&.Mui-selected": {
              backgroundColor: p.accent,
              "& .MuiListItemIcon-root": { color: primary },
              "& .MuiListItemText-primary": { color: primary, fontWeight: 600 },
            },
          },
        },
      },
      MuiOutlinedInput: {
        styleOverrides: {
          root: {
            backgroundColor: p.surface,
            borderRadius: RADIUS_MD,
            "& .MuiOutlinedInput-notchedOutline": { borderColor: p.border },
          },
        },
      },
    },
  };

  return createTheme(options);
}
