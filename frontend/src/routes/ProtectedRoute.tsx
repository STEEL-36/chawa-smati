import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import { useEffect } from "react";
import { CircularProgress, Box, Typography, Button } from "@mui/material";

/** Path segment → ROLE_ACCESS module key (mirrors main.py ALL_NAV). */
const PATH_MODULE: Record<string, string> = {
  dashboard: "dashboard",
  manager: "manager",
  inventory: "inventory",
  sales: "sales",
  crm: "crm",
  expenses: "expenses",
  invoices: "invoices",
  claims: "claims",
  accounts: "accounts",
  hr: "hr",
  users: "users",
  documents: "documents",
  restaurant: "restaurant",
  settings: "settings",
  reports: "manager",
};

function moduleForPath(pathname: string): string | null {
  const parts = pathname.split("/").filter(Boolean);
  // /app/<segment>
  if (parts[0] !== "app" || !parts[1]) return "dashboard";
  return PATH_MODULE[parts[1]] ?? null;
}

export default function ProtectedRoute() {
  const { user, loading, loadMe, canAccess, profile } = useAuthStore();
  const location = useLocation();
  const hasToken = typeof window !== "undefined" && !!localStorage.getItem("access_token");

  useEffect(() => {
    if (!user && localStorage.getItem("access_token")) loadMe();
  }, [user, loadMe]);

  // Token present but session not loaded yet — avoid bounce-to-login flash / hang gap.
  if (loading || (!user && hasToken)) {
    return (
      <Box sx={{ display: "grid", placeItems: "center", minHeight: "60vh" }}>
        <CircularProgress />
      </Box>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;

  const module = moduleForPath(location.pathname);
  if (module && !canAccess(module)) {
    return (
      <Box sx={{ display: "grid", placeItems: "center", minHeight: "50vh", p: 3, gap: 2 }}>
        <Typography variant="h6">Access denied</Typography>
        <Typography color="text.secondary" textAlign="center">
          Your role does not include the {module} module.
        </Typography>
        <Button variant="contained" href="/app/dashboard">Go to Dashboard</Button>
      </Box>
    );
  }

  if (module === "restaurant") {
    const bt = String(profile?.business_type ?? "").trim().toLowerCase();
    const isRestaurant =
      ["restaurant / food", "restaurant", "food", "food service"].includes(bt)
      || bt.includes("restaurant")
      || bt.includes("food");
    if (!isRestaurant) {
      return <Navigate to="/app/dashboard" replace />;
    }
  }

  return <Outlet />;
}
