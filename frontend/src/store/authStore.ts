import { create } from "zustand";
import { fetchMe, logout as apiLogout } from "@/services/auth";

interface WorkspaceProfile {
  business_name?: string;
  business_type?: string;
  currency?: string;
  vat_percent?: number;
  default_invoice_due_days?: number;
}

/** Flet shell branding from /auth/me (company logo + accent). */
export interface WorkspaceBranding {
  brand_name?: string;
  legal_name?: string;
  logo_url?: string;
  accent_color?: string;
  tagline?: string;
  [key: string]: unknown;
}

interface AuthState {
  user: Record<string, unknown> | null;
  organizationId: number | null;
  organizations: Array<{ id: number; name: string; role: string }>;
  profile: WorkspaceProfile | null;
  branding: WorkspaceBranding | null;
  role: string;
  allowedModules: string[];
  loading: boolean;
  loadMe: () => Promise<void>;
  logout: () => Promise<void>;
  setUser: (user: Record<string, unknown> | null) => void;
  canAccess: (module: string) => boolean;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  organizationId: null,
  organizations: [],
  profile: null,
  branding: null,
  role: "",
  allowedModules: [],
  loading: false,
  loadMe: async () => {
    set({ loading: true });
    try {
      const data = await fetchMe();
      set({
        user: data.user,
        organizationId: data.organization_id,
        organizations: data.organizations || [],
        profile: (data.profile as WorkspaceProfile) || null,
        branding: (data.branding as WorkspaceBranding) || null,
        role: (data as { role?: string }).role || (data.user as { role?: string })?.role || "",
        allowedModules: (data as { allowed_modules?: string[] }).allowed_modules || [],
        loading: false,
      });
    } catch {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      set({
        user: null, organizationId: null, organizations: [],
        profile: null, branding: null, role: "", allowedModules: [], loading: false,
      });
    }
  },
  logout: async () => {
    await apiLogout();
    set({
      user: null, organizationId: null, organizations: [],
      profile: null, branding: null, role: "", allowedModules: [],
    });
  },
  setUser: (user) => set({ user }),
  canAccess: (module) => {
    // While auth is still loading, avoid blanking the shell (Flet shows dashboard chrome).
    if (get().loading) return module === "dashboard";
    // Fail-closed after load: empty modules means no access.
    const mods = get().allowedModules;
    if (!mods.length) return false;
    return mods.includes(module);
  },
}));
