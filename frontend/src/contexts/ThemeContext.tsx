import { useEffect, useMemo, useState, createContext, useContext, ReactNode } from "react";
import { CssBaseline, ThemeProvider } from "@mui/material";
import { buildTheme, brandBlue, brandOrange } from "@/theme";
import { fetchBranding } from "@/services/settings";
import { useAuthStore } from "@/store/authStore";

type Mode = "light" | "dark";

interface BrandState {
  primary: string;
  secondary: string;
}

const ThemeModeContext = createContext<{ mode: Mode; toggle: () => void; brand: BrandState }>({
  mode: "light",
  toggle: () => undefined,
  brand: { primary: brandBlue, secondary: brandOrange },
});

export function useThemeMode() {
  return useContext(ThemeModeContext);
}

export function AppThemeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<Mode>(
    () => (localStorage.getItem("theme_mode") as Mode) || "light",
  );
  const [brand, setBrand] = useState<BrandState>({ primary: brandBlue, secondary: brandOrange });
  const authBranding = useAuthStore((s) => s.branding);
  const organizationId = useAuthStore((s) => s.organizationId);

  // Prefer live /auth/me branding (Flet shell accent); fall back to settings fetch.
  useEffect(() => {
    const accent = String(authBranding?.accent_color || "").trim();
    const secondary = String((authBranding as { secondary_color?: string } | null)?.secondary_color || "").trim();
    if (accent || secondary) {
      setBrand({
        primary: accent || brandBlue,
        secondary: secondary || brandOrange,
      });
      return;
    }
    if (!localStorage.getItem("access_token") || !organizationId) return;
    fetchBranding()
      .then((data) => {
        const b = data as { accent_color?: string; secondary_color?: string };
        if (b.accent_color || b.secondary_color) {
          setBrand({
            primary: b.accent_color || brandBlue,
            secondary: b.secondary_color || brandOrange,
          });
        }
      })
      .catch(() => undefined);
  }, [authBranding, organizationId]);

  const theme = useMemo(() => buildTheme(mode, brand), [mode, brand]);
  const toggle = () => {
    setMode((m) => {
      const next = m === "light" ? "dark" : "light";
      localStorage.setItem("theme_mode", next);
      return next;
    });
  };
  return (
    <ThemeModeContext.Provider value={{ mode, toggle, brand }}>
      <ThemeProvider theme={theme}>
        <CssBaseline />
        {children}
      </ThemeProvider>
    </ThemeModeContext.Provider>
  );
}
