import { Outlet, useNavigate, useLocation } from "react-router-dom";
import {
  Box, Button, Drawer, IconButton, List, ListItemButton, ListItemIcon,
  ListItemText, Typography, useMediaQuery, useTheme, BottomNavigation, BottomNavigationAction, Paper,
} from "@mui/material";
import MenuIcon from "@mui/icons-material/Menu";
import DashboardOutlinedIcon from "@mui/icons-material/DashboardOutlined";
import BusinessOutlinedIcon from "@mui/icons-material/BusinessOutlined";
import ManageAccountsOutlinedIcon from "@mui/icons-material/ManageAccountsOutlined";
import CardMembershipOutlinedIcon from "@mui/icons-material/CardMembershipOutlined";
import PaymentsOutlinedIcon from "@mui/icons-material/PaymentsOutlined";
import SupportAgentOutlinedIcon from "@mui/icons-material/SupportAgentOutlined";
import SecurityOutlinedIcon from "@mui/icons-material/SecurityOutlined";
import AnalyticsOutlinedIcon from "@mui/icons-material/AnalyticsOutlined";
import BackupOutlinedIcon from "@mui/icons-material/BackupOutlined";
import MonitorHeartOutlinedIcon from "@mui/icons-material/MonitorHeartOutlined";
import SwitchAccountOutlinedIcon from "@mui/icons-material/SwitchAccountOutlined";
import HistoryOutlinedIcon from "@mui/icons-material/HistoryOutlined";
import LogoutIcon from "@mui/icons-material/Logout";
import AppsIcon from "@mui/icons-material/Apps";
import { useState } from "react";
import { usePlatformAuthStore } from "@/store/platformAuthStore";
import { SHELL_SIDEBAR_WIDTH, light, dark } from "@/theme";
import { useThemeMode } from "@/contexts/ThemeContext";
import BrandLogo from "@/components/BrandLogo";
import PlatformErrorBoundary from "@/components/platform/PlatformErrorBoundary";

const NAV = [
  { path: "/platform/dashboard", label: "Dashboard", icon: <DashboardOutlinedIcon fontSize="small" /> },
  { path: "/platform/tenants", label: "Tenants", icon: <BusinessOutlinedIcon fontSize="small" /> },
  { path: "/platform/users", label: "Users", icon: <ManageAccountsOutlinedIcon fontSize="small" /> },
  { path: "/platform/plans", label: "Plans", icon: <CardMembershipOutlinedIcon fontSize="small" /> },
  { path: "/platform/billing", label: "Billing", icon: <PaymentsOutlinedIcon fontSize="small" /> },
  { path: "/platform/support", label: "Support", icon: <SupportAgentOutlinedIcon fontSize="small" /> },
  { path: "/platform/security", label: "Security", icon: <SecurityOutlinedIcon fontSize="small" /> },
  { path: "/platform/analytics", label: "Analytics", icon: <AnalyticsOutlinedIcon fontSize="small" /> },
  { path: "/platform/backups", label: "Backups", icon: <BackupOutlinedIcon fontSize="small" /> },
  { path: "/platform/system", label: "System", icon: <MonitorHeartOutlinedIcon fontSize="small" /> },
  { path: "/platform/impersonation", label: "Impersonation", icon: <SwitchAccountOutlinedIcon fontSize="small" /> },
  { path: "/platform/audit", label: "Audit", icon: <HistoryOutlinedIcon fontSize="small" /> },
];

const MOBILE_TABS = [
  { key: "dashboard", label: "Home", path: "/platform/dashboard", icon: <DashboardOutlinedIcon /> },
  { key: "tenants", label: "Tenants", path: "/platform/tenants", icon: <BusinessOutlinedIcon /> },
  { key: "users", label: "Users", path: "/platform/users", icon: <ManageAccountsOutlinedIcon /> },
  { key: "more", label: "More", path: "", icon: <AppsIcon /> },
];

export default function PlatformLayout() {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("md"));
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout, role } = usePlatformAuthStore();
  const { mode } = useThemeMode();
  const tokens = mode === "dark" ? dark : light;

  const sidebar = (
    <Box sx={{ width: SHELL_SIDEBAR_WIDTH, p: 2, height: "100%", bgcolor: tokens.nav }}>
      <BrandLogo width={120} height={32} />
      <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1, mb: 2 }}>
        Platform Control
      </Typography>
      <List dense>
        {NAV.map((item) => (
          <ListItemButton
            key={item.path}
            selected={location.pathname.startsWith(item.path)}
            onClick={() => { navigate(item.path); setOpen(false); }}
          >
            <ListItemIcon sx={{ minWidth: 36 }}>{item.icon}</ListItemIcon>
            <ListItemText primary={item.label} />
          </ListItemButton>
        ))}
      </List>
      <Box sx={{ mt: "auto", pt: 2 }}>
        <Typography variant="body2" sx={{ mb: 1 }}>
          {(user as { full_name?: string })?.full_name}
        </Typography>
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 1 }}>
          {role.replace(/_/g, " ")}
        </Typography>
        <Button size="small" startIcon={<LogoutIcon />} onClick={() => logout().then(() => { window.location.href = "/platform/login"; })}>
          Sign out
        </Button>
      </Box>
    </Box>
  );

  const mobileIndex = (() => {
    const match = MOBILE_TABS.findIndex(
      (t) => t.key !== "more" && t.path && location.pathname.startsWith(t.path),
    );
    return match >= 0 ? match : MOBILE_TABS.findIndex((t) => t.key === "more");
  })();

  return (
    <Box sx={{ display: "flex", minHeight: "100vh", bgcolor: "background.default" }}>
      {isMobile && (
        <Box
          sx={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            zIndex: (t) => t.zIndex.appBar,
            bgcolor: tokens.nav,
            borderBottom: `1px solid ${tokens.border}`,
            display: "flex",
            alignItems: "center",
            gap: 1,
            px: 1,
            py: 0.75,
          }}
        >
          <IconButton onClick={() => setOpen(true)} size="small">
            <MenuIcon />
          </IconButton>

          <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, flex: 1, minWidth: 0 }}>
            <BrandLogo width={110} height={30} />
            <Typography noWrap sx={{ fontSize: 13, color: tokens.text, fontWeight: 600 }}>
              {(user as { full_name?: string })?.full_name?.split(" ")[0] || "Admin"}
            </Typography>
          </Box>

          <IconButton
            size="small"
            onClick={() => logout().then(() => { window.location.href = "/platform/login"; })}
            aria-label="Sign out"
          >
            <LogoutIcon fontSize="small" />
          </IconButton>
        </Box>
      )}

      {!isMobile && sidebar}
      {isMobile && (
        <Drawer open={open} onClose={() => setOpen(false)}>
          {sidebar}
        </Drawer>
      )}
      <Box
        component="main"
        sx={{
          flex: 1,
          p: { xs: 2, md: 3 },
          mt: isMobile ? 6 : 0,
          pb: isMobile ? 10 : 3,
        }}
      >
        <PlatformErrorBoundary>
          <Outlet />
        </PlatformErrorBoundary>
      </Box>

      {isMobile && (
        <Paper
          sx={{
            position: "fixed",
            bottom: 0,
            left: 0,
            right: 0,
            zIndex: (t) => t.zIndex.appBar,
            borderTop: `1px solid ${tokens.border}`,
          }}
          elevation={0}
        >
          <BottomNavigation
            showLabels
            value={mobileIndex}
            onChange={(_, idx) => {
              const tab = MOBILE_TABS[idx];
              if (!tab) return;
              if (tab.key === "more") {
                setOpen(true);
              } else {
                setOpen(false);
                navigate(tab.path);
              }
            }}
            sx={{ bgcolor: tokens.nav }}
          >
            {MOBILE_TABS.map((t) => (
              <BottomNavigationAction key={t.key} label={t.label} icon={t.icon} />
            ))}
          </BottomNavigation>
        </Paper>
      )}
    </Box>
  );
}
