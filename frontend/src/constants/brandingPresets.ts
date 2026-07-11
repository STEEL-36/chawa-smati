export interface BrandingPreset {
  label: string;
  industry: string;
  accent_color: string;
  secondary_color: string;
  tagline: string;
}

export const BRANDING_PRESETS: Record<string, BrandingPreset> = {
  "Retail - Premium Commerce": {
    label: "Retail - Premium Commerce",
    industry: "retail",
    accent_color: "#2C3E9A",
    secondary_color: "#F16E22",
    tagline: "Delight customers at every touchpoint.",
  },
  "Services - Trust & Clarity": {
    label: "Services - Trust & Clarity",
    industry: "services",
    accent_color: "#0EA5E9",
    secondary_color: "#22C55E",
    tagline: "Trusted service, measurable outcomes.",
  },
  "Manufacturing - Industrial Pro": {
    label: "Manufacturing - Industrial Pro",
    industry: "manufacturing",
    accent_color: "#1D4ED8",
    secondary_color: "#F59E0B",
    tagline: "Precision operations. Predictable delivery.",
  },
  "Restaurant - Hospitality Modern": {
    label: "Restaurant - Hospitality Modern",
    industry: "restaurant",
    accent_color: "#DC2626",
    secondary_color: "#F59E0B",
    tagline: "Great food. Fast flow. Happy guests.",
  },
  "Healthcare - Clean Care": {
    label: "Healthcare - Clean Care",
    industry: "healthcare",
    accent_color: "#0F766E",
    secondary_color: "#2563EB",
    tagline: "Care quality with operational confidence.",
  },
};

function luminance(hex: string): number {
  const c = hex.replace("#", "");
  const r = parseInt(c.slice(0, 2), 16) / 255;
  const g = parseInt(c.slice(2, 4), 16) / 255;
  const b = parseInt(c.slice(4, 6), 16) / 255;
  const lin = (v: number) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

export function contrastRatio(bg: string, fg = "#FFFFFF"): number {
  const l1 = luminance(bg) + 0.05;
  const l2 = luminance(fg) + 0.05;
  return l1 > l2 ? l1 / l2 : l2 / l1;
}

export function contrastLabel(ratio: number): string {
  if (ratio >= 7) return "AAA";
  if (ratio >= 4.5) return "AA";
  if (ratio >= 3) return "AA Large";
  return "Fail";
}
