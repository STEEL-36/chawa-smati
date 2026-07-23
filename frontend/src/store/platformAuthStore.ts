import { create } from "zustand";
import { platformFetchMe, platformLogout } from "@/services/platformApi";

interface PlatformAuthState {
  user: Record<string, unknown> | null;
  role: string;
  loading: boolean;
  loadMe: () => Promise<void>;
  logout: () => Promise<void>;
}

export const usePlatformAuthStore = create<PlatformAuthState>((set) => ({
  user: null,
  role: "",
  loading: false,
  loadMe: async () => {
    set({ loading: true });
    try {
      const data = await platformFetchMe();
      set({
        user: data.user,
        role: data.role || data.user?.platform_role || "",
        loading: false,
      });
    } catch {
      localStorage.removeItem("platform_access_token");
      localStorage.removeItem("platform_refresh_token");
      set({ user: null, role: "", loading: false });
    }
  },
  logout: async () => {
    await platformLogout();
    set({ user: null, role: "" });
  },
}));
