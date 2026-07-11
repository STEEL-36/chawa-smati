import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useEffect } from "react";
import { Box, CircularProgress } from "@mui/material";
import { usePlatformAuthStore } from "@/store/platformAuthStore";

export default function PlatformProtectedRoute() {
  const { user, loading, loadMe } = usePlatformAuthStore();
  const location = useLocation();

  useEffect(() => {
    if (!user) loadMe();
  }, [user, loadMe]);

  if (loading) {
    return (
      <Box sx={{ display: "grid", placeItems: "center", minHeight: "60vh" }}>
        <CircularProgress />
      </Box>
    );
  }
  if (!user) {
    return <Navigate to="/platform/login" replace state={{ from: location }} />;
  }
  return <Outlet />;
}
