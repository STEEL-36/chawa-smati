import { Outlet, useNavigate, useLocation } from "react-router-dom";
import {
  Box, Button, Drawer, IconButton, List, ListItemButton, ListItemIcon,
  ListItemText, Typography, useMediaQuery, useTheme,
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

  return (
    <Box sx={{ display: "flex", minHeight: "100vh" }}>
      {!isMobile && sidebar}
      {isMobile && (
        <Drawer open={open} onClose={() => setOpen(false)}>
          {sidebar}
        </Drawer>
      )}
      <Box component="main" sx={{ flex: 1, p: { xs: 2, md: 3 } }}>
        {isMobile && (
          <IconButton onClick={() => setOpen(true)} sx={{ mb: 1 }}>
            <MenuIcon />
          </IconButton>
        )}
        <PlatformErrorBoundary>
          <Outlet />
        </PlatformErrorBoundary>
      </Box>
    </Box>
  );
}
