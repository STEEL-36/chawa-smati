import { Outlet, useNavigate, useLocation } from "react-router-dom";
import {
  Box, Button, Drawer, IconButton, List, ListItemButton, ListItemIcon,
  ListItemText, Typography, useMediaQuery, useTheme, MenuItem, Select,
  FormControl, BottomNavigation, BottomNavigationAction, Paper, Avatar,
  Divider, SelectChangeEvent, Theme,
} from "@mui/material";
import MenuIcon from "@mui/icons-material/Menu";
import DashboardOutlinedIcon from "@mui/icons-material/DashboardOutlined";
import AdminPanelSettingsOutlinedIcon from "@mui/icons-material/AdminPanelSettingsOutlined";
import Inventory2OutlinedIcon from "@mui/icons-material/Inventory2Outlined";
import PointOfSaleOutlinedIcon from "@mui/icons-material/PointOfSaleOutlined";
import SupervisedUserCircleOutlinedIcon from "@mui/icons-material/SupervisedUserCircleOutlined";
import ReceiptLongOutlinedIcon from "@mui/icons-material/ReceiptLongOutlined";
import DescriptionOutlinedIcon from "@mui/icons-material/DescriptionOutlined";
import RequestPageOutlinedIcon from "@mui/icons-material/RequestPageOutlined";
import AccountBalanceOutlinedIcon from "@mui/icons-material/AccountBalanceOutlined";
import PeopleOutlinedIcon from "@mui/icons-material/PeopleOutlined";
import ManageAccountsOutlinedIcon from "@mui/icons-material/ManageAccountsOutlined";
import FolderOutlinedIcon from "@mui/icons-material/FolderOutlined";
import RestaurantMenuOutlinedIcon from "@mui/icons-material/RestaurantMenuOutlined";
import SettingsOutlinedIcon from "@mui/icons-material/SettingsOutlined";
import CategoryOutlinedIcon from "@mui/icons-material/CategoryOutlined";
import HandymanOutlinedIcon from "@mui/icons-material/HandymanOutlined";
import MiscellaneousServicesOutlinedIcon from "@mui/icons-material/MiscellaneousServicesOutlined";
import LogoutIcon from "@mui/icons-material/Logout";
import DarkModeOutlinedIcon from "@mui/icons-material/DarkModeOutlined";
import LightModeOutlinedIcon from "@mui/icons-material/LightModeOutlined";
import AppsIcon from "@mui/icons-material/Apps";
import { useState, ReactElement } from "react";
import { useQuery } from "@tanstack/react-query";
import { switchOrganization } from "@/services/auth";
import { fetchServicesFlags, fetchWorkspaceConfig } from "@/services/settings";
import { useAuthStore } from "@/store/authStore";
import { useThemeMode } from "@/contexts/ThemeContext";
import { SHELL_SIDEBAR_WIDTH, light, dark } from "@/theme";

/** Mirrors main.py ALL_NAV (+ restaurant insert). */
const NAV: Array<{
  path: string;
  label: string;
  icon: ReactElement;
  module: string;
  mobileKey?: string;
  /** When set, nav item is shown only if this services.* flag is true. */
  servicesFlag?: string;
  /** Hide when workspace inventory_mode is none (service businesses without stock). */
  hideWhenNoInventory?: boolean;
  /** Hybrid stock split: sales | materials */
  stockBucket?: "sales" | "materials";
  /** Catalog split: storable inventory vs sellable services */
  productType?: "storable" | "service";
}> = [
  { path: "/app/dashboard", label: "Dashboard", icon: <DashboardOutlinedIcon fontSize="small" />, module: "dashboard", mobileKey: "dashboard" },
  { path: "/app/manager", label: "Manager Ops", icon: <AdminPanelSettingsOutlinedIcon fontSize="small" />, module: "manager" },
  { path: "/app/inventory", label: "Inventory", icon: <Inventory2OutlinedIcon fontSize="small" />, module: "inventory", mobileKey: "inventory", hideWhenNoInventory: true },
  // Restaurant Ops is inserted after Inventory when workspace is restaurant (main.py insert(3)).
  { path: "/app/restaurant", label: "Restaurant Ops", icon: <RestaurantMenuOutlinedIcon fontSize="small" />, module: "restaurant" },
  { path: "/app/sales", label: "Sales", icon: <PointOfSaleOutlinedIcon fontSize="small" />, module: "sales", mobileKey: "sales" },
  { path: "/app/services", label: "Services", icon: <HandymanOutlinedIcon fontSize="small" />, module: "services", servicesFlag: "job_cards" },
  { path: "/app/crm", label: "CRM", icon: <SupervisedUserCircleOutlinedIcon fontSize="small" />, module: "crm" },
  { path: "/app/expenses", label: "Expenses", icon: <ReceiptLongOutlinedIcon fontSize="small" />, module: "expenses" },
  { path: "/app/invoices", label: "Invoices", icon: <DescriptionOutlinedIcon fontSize="small" />, module: "invoices" },
  { path: "/app/claims", label: "My Claims", icon: <RequestPageOutlinedIcon fontSize="small" />, module: "claims" },
  { path: "/app/accounts", label: "Accounts", icon: <AccountBalanceOutlinedIcon fontSize="small" />, module: "accounts" },
  { path: "/app/hr", label: "Human Resources", icon: <PeopleOutlinedIcon fontSize="small" />, module: "hr" },
  { path: "/app/users", label: "Staff Accounts", icon: <ManageAccountsOutlinedIcon fontSize="small" />, module: "users" },
  { path: "/app/documents", label: "Documents", icon: <FolderOutlinedIcon fontSize="small" />, module: "documents" },
  { path: "/app/settings", label: "Admin Portal", icon: <SettingsOutlinedIcon fontSize="small" />, module: "settings" },
];

const MOBILE_TABS = [
  { key: "dashboard", label: "Home", path: "/app/dashboard" },
  { key: "sales", label: "Sales", path: "/app/sales" },
  { key: "inventory", label: "Inventory", path: "/app/inventory" },
  { key: "more", label: "More", path: "" },
];

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "B";
  return parts.slice(0, 2).map((w) => w[0]?.toUpperCase() || "").join("") || "B";
}

export default function AppLayout() {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("md"));
  const isTablet = useMediaQuery(theme.breakpoints.between("md", "lg"));
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout, organizations, organizationId, loadMe, canAccess, profile, role, branding } = useAuthStore();
  const { mode, toggle } = useThemeMode();
  const tokens = mode === "dark" ? dark : light;

  const servicesFlagsQ = useQuery({
    queryKey: ["settings", "services"],
    queryFn: fetchServicesFlags,
    staleTime: 60_000,
  });
  const workspaceQ = useQuery({
    queryKey: ["settings", "workspace"],
    queryFn: fetchWorkspaceConfig,
    staleTime: 60_000,
  });
  const servicesFlags = servicesFlagsQ.data ?? {};
  const workspaceMode = String(workspaceQ.data?.mode || "retail").toLowerCase();
  const inventoryMode = String(workspaceQ.data?.inventory_mode || "sales");
  const hideInventoryNav = inventoryMode === "none";
  const navPack = workspaceQ.data?.nav || { hide: [], order_boost: [], labels: {} };
  const navHide = new Set((navPack.hide || []).map(String));
  const navLabels = navPack.labels || {};
  const navBoost = (navPack.order_boost || []).map(String);
  // Hybrid: Inventory = sellable stock. Materials = own-use consumables.
  const termInventory =
    workspaceMode === "hybrid"
      ? "Inventory"
      : String(
          workspaceQ.data?.terminology?.inventory || navLabels.inventory || "Inventory",
        );
  const termMaterials = String(
    (workspaceQ.data?.terminology as { materials?: string } | undefined)?.materials
      || navLabels.materials
      || "Materials",
  );
  const termServiceCatalog = String(
    navLabels.service_catalog || "Service Catalog",
  );
  const catalogEnabled = Boolean((servicesFlags as Record<string, boolean>).catalog);

  const isRestaurant = (() => {
    const bt = String(profile?.business_type ?? "").trim().toLowerCase();
    return ["restaurant / food", "restaurant", "food", "food service"].includes(bt)
      || bt.includes("restaurant") || bt.includes("food");
  })();

  // Flet main.py: brand_name from org branding, else profile business_name
  const brandName = (
    String(branding?.brand_name || "").trim()
    || String(profile?.business_name || "").trim()
    || "Workspace"
  );
  const orgLogoUrl = String(branding?.logo_url || "").trim();
  const brandAccent = String(branding?.accent_color || "").trim() || theme.palette.primary.main;
  const userName = String((user as { full_name?: string })?.full_name || "User");
  const roleLabel = role
    ? role.replace(/_/g, " ").replace(/\b\w/g, (c: string) => c.toUpperCase())
    : "User";

  const visibleNav = (() => {
    const filtered = NAV.filter((item) => {
      if (!canAccess(item.module)) return false;
      if (item.module === "restaurant" && !isRestaurant) return false;
      if (item.servicesFlag && !Boolean((servicesFlags as Record<string, boolean>)[item.servicesFlag])) {
        return false;
      }
      if (item.hideWhenNoInventory && hideInventoryNav) return false;
      if (navHide.has(item.module)) return false;
      return true;
    });
    const withHybridSplit =
      workspaceMode === "hybrid" && !hideInventoryNav
        ? filtered.flatMap((item) => {
            if (item.module !== "inventory") return [item];
            return [
              {
                ...item,
                path: "/app/inventory?bucket=sales",
                label: "Inventory",
                stockBucket: "sales" as const,
                productType: "storable" as const,
                icon: <Inventory2OutlinedIcon fontSize="small" />,
              },
              {
                ...item,
                path: "/app/inventory?bucket=materials",
                label: termMaterials,
                stockBucket: "materials" as const,
                productType: "storable" as const,
                mobileKey: undefined,
                icon: <CategoryOutlinedIcon fontSize="small" />,
              },
            ];
          })
        : filtered.map((item) =>
            item.module === "inventory" && catalogEnabled
              ? { ...item, path: "/app/inventory", productType: "storable" as const }
              : item,
          );
    const withCatalogSplit = catalogEnabled
      ? withHybridSplit.flatMap((item) => {
          if (item.module !== "inventory" || item.stockBucket === "materials") return [item];
          if (item.productType === "service") return [item];
          const servicePath =
            workspaceMode === "hybrid"
              ? "/app/inventory?bucket=sales&type=service"
              : "/app/inventory?type=service";
          // Insert Service Catalog immediately after the sales inventory item.
          if (item.stockBucket === "sales" || !item.stockBucket) {
            return [
              { ...item, productType: "storable" as const },
              {
                ...item,
                path: servicePath,
                label: termServiceCatalog,
                productType: "service" as const,
                stockBucket: item.stockBucket,
                mobileKey: undefined,
                hideWhenNoInventory: false,
                icon: <MiscellaneousServicesOutlinedIcon fontSize="small" />,
              },
            ];
          }
          return [item];
        })
      : withHybridSplit;
    // Pure service workspaces hide Inventory nav — still expose Service Catalog.
    const withServiceOnly =
      catalogEnabled && hideInventoryNav && !withCatalogSplit.some((i) => i.productType === "service")
        ? [
            ...withCatalogSplit,
            {
              path: "/app/inventory?type=service",
              label: termServiceCatalog,
              icon: <MiscellaneousServicesOutlinedIcon fontSize="small" />,
              module: "inventory",
              productType: "service" as const,
              stockBucket: undefined,
              mobileKey: undefined,
              servicesFlag: undefined,
              hideWhenNoInventory: false,
            },
          ]
        : withCatalogSplit;
    if (!navBoost.length) return withServiceOnly;
    const boostRank = (mod: string) => {
      const i = navBoost.indexOf(mod);
      return i >= 0 ? i : navBoost.length + 50;
    };
    return [...withServiceOnly].sort((a, b) => {
      const da = boostRank(a.module) - boostRank(b.module);
      if (da !== 0) return da;
      return withServiceOnly.indexOf(a) - withServiceOnly.indexOf(b);
    });
  })();
  const mobileTabs = MOBILE_TABS.filter(
    (t) => t.key === "more" || visibleNav.some((n) => n.mobileKey === t.key),
  ).map((t) =>
    t.key === "inventory" ? { ...t, label: termInventory, path: workspaceMode === "hybrid" ? "/app/inventory?bucket=sales" : "/app/inventory" } : t,
  );

  const mobileIndex = (() => {
    const match = mobileTabs.findIndex((t) => t.key !== "more" && location.pathname.startsWith(t.path));
    return match >= 0 ? match : mobileTabs.findIndex((t) => t.key === "more");
  })();

  const brandHeader = (
    <Box sx={{ px: 1.75, py: 2, display: "flex", alignItems: "center", gap: 1.5 }}>
      <Avatar
        src={orgLogoUrl || undefined}
        alt={brandName}
        imgProps={{ style: { objectFit: "contain" } }}
        sx={{
          width: 40,
          height: 40,
          bgcolor: orgLogoUrl ? tokens.surface : brandAccent,
          color: "#fff",
          fontSize: 13,
          fontWeight: 700,
          borderRadius: "12px",
          border: orgLogoUrl ? `1px solid ${tokens.border}` : "none",
        }}
        variant="rounded"
      >
        {initials(brandName)}
      </Avatar>
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Typography
          sx={{ fontSize: 13, fontWeight: 600, color: tokens.text, lineHeight: 1.3 }}
          noWrap
          title={brandName}
        >
          {brandName}
        </Typography>
        <Typography sx={{ fontSize: 10, color: tokens.muted }}>Workspace</Typography>
      </Box>
    </Box>
  );

  const drawer = (
    <Box sx={{ display: "flex", flexDirection: "column", height: "100%" }}>
      {brandHeader}
      <Divider sx={{ borderColor: tokens.border }} />
      <Typography
        sx={{
          px: 2.5,
          pt: 1.5,
          pb: 0.5,
          fontSize: 10,
          fontWeight: 700,
          letterSpacing: 0.6,
          color: tokens.muted,
          textTransform: "uppercase",
        }}
      >
        {roleLabel}
      </Typography>
      <List dense sx={{ flex: 1, overflow: "auto", py: 0.5 }}>
        {visibleNav.map((item) => {
          const params = new URLSearchParams(location.search);
          const bucketParam = params.get("bucket");
          const typeParam = (params.get("type") || "storable").toLowerCase();
          const itemType = item.productType || "storable";
          const isSelected = item.module === "inventory"
            ? location.pathname.startsWith("/app/inventory")
              && (item.stockBucket
                ? (bucketParam || "sales") === item.stockBucket
                : workspaceMode !== "hybrid" || !bucketParam || bucketParam === "sales")
              && typeParam === itemType
            : location.pathname.startsWith(item.path);
          return (
            <ListItemButton
              key={`${item.path}:${item.stockBucket || ""}:${item.productType || ""}`}
              selected={isSelected}
              onClick={() => {
                navigate(item.path);
                if (isMobile) setOpen(false);
              }}
              sx={{ py: 1, px: 1.5 }}
            >
              <ListItemIcon sx={{ minWidth: 36, color: isSelected ? "primary.main" : tokens.muted }}>
                {item.icon}
              </ListItemIcon>
              <ListItemText
                primary={
                  item.productType === "service"
                    ? termServiceCatalog
                    : item.stockBucket === "materials"
                    ? termMaterials
                    : item.stockBucket === "sales"
                      ? "Inventory"
                      : item.module === "inventory"
                        ? (navLabels.inventory || termInventory || item.label)
                        : (navLabels[item.module] || item.label)
                }
                primaryTypographyProps={{
                  fontSize: 13,
                  fontWeight: isSelected ? 600 : 400,
                  color: isSelected ? "primary.main" : tokens.muted,
                }}
              />
            </ListItemButton>
          );
        })}
      </List>
      <Divider sx={{ borderColor: tokens.border }} />
      <Box sx={{ px: 1.5, py: 1 }}>
        {organizations.length > 0 && (
          <FormControl size="small" fullWidth sx={{ mb: 1 }}>
            <Select
              value={organizationId ?? ""}
              displayEmpty
              onChange={async (e: SelectChangeEvent<unknown>) => {
                await switchOrganization(Number(e.target.value));
                await loadMe();
                window.location.reload();
              }}
              sx={{ fontSize: 12, bgcolor: tokens.surface }}
            >
              {organizations.map((o: { id: number; name: string }) => (
                <MenuItem key={o.id} value={o.id} sx={{ fontSize: 13 }}>
                  {o.name}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        )}
        <Button
          fullWidth
          size="small"
          variant="outlined"
          sx={{ mb: 1, fontSize: 12, textTransform: "none" }}
          onClick={() => {
            navigate("/onboarding");
            if (isMobile) setOpen(false);
          }}
        >
          Create workspace
        </Button>
        <ListItemButton onClick={toggle} sx={{ borderRadius: "10px", mb: 0.5 }}>
          <ListItemIcon sx={{ minWidth: 36, color: tokens.muted }}>
            {mode === "light" ? <DarkModeOutlinedIcon fontSize="small" /> : <LightModeOutlinedIcon fontSize="small" />}
          </ListItemIcon>
          <ListItemText
            primary={mode === "light" ? "Dark mode" : "Light mode"}
            primaryTypographyProps={{ fontSize: 13, color: tokens.muted }}
          />
        </ListItemButton>
        <ListItemButton
          onClick={() => logout().then(() => { window.location.href = "/"; })}
          sx={{ borderRadius: "10px" }}
        >
          <ListItemIcon sx={{ minWidth: 36 }}>
            <Avatar sx={{ width: 28, height: 28, bgcolor: "primary.main", fontSize: 12, fontWeight: 700 }}>
              {userName.charAt(0).toUpperCase()}
            </Avatar>
          </ListItemIcon>
          <ListItemText
            primary={userName.split(" ")[0]}
            secondary="Logout"
            primaryTypographyProps={{ fontSize: 13, fontWeight: 600, color: tokens.text }}
            secondaryTypographyProps={{ fontSize: 11, color: tokens.muted }}
          />
          <LogoutIcon fontSize="small" sx={{ color: tokens.muted }} />
        </ListItemButton>
      </Box>
    </Box>
  );

  const showPermanentDrawer = !isMobile;
  const drawerWidth = isTablet ? 72 : SHELL_SIDEBAR_WIDTH;

  return (
    <Box sx={{ display: "flex", minHeight: "100vh", bgcolor: "background.default" }}>
      {isMobile && (
        <Box
          sx={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            zIndex: (t: Theme) => t.zIndex.appBar,
            bgcolor: tokens.nav,
            borderBottom: `1px solid ${tokens.border}`,
            display: "flex",
            alignItems: "center",
            px: 1,
            py: 0.75,
            gap: 1,
          }}
        >
          <IconButton onClick={() => setOpen(true)} size="small">
            <MenuIcon />
          </IconButton>
          <Typography sx={{ flex: 1, fontSize: 14, fontWeight: 600 }} noWrap>
            {userName.split(" ")[0]} · {brandName}
          </Typography>
          <IconButton size="small" onClick={() => logout().then(() => { window.location.href = "/"; })}>
            <LogoutIcon fontSize="small" />
          </IconButton>
        </Box>
      )}

      <Drawer
        variant={isMobile ? "temporary" : "permanent"}
        open={isMobile ? open : true}
        onClose={() => setOpen(false)}
        sx={{
          width: showPermanentDrawer ? drawerWidth : 0,
          flexShrink: 0,
          [`& .MuiDrawer-paper`]: {
            width: isMobile ? SHELL_SIDEBAR_WIDTH : drawerWidth,
            boxSizing: "border-box",
            bgcolor: tokens.nav,
            borderRight: `1px solid ${tokens.border}`,
            overflowX: "hidden",
          },
        }}
      >
        {isTablet && !isMobile ? (
          <Box sx={{ py: 1 }}>
            <Box sx={{ display: "flex", justifyContent: "center", py: 1.5 }}>
              <Avatar
                src={orgLogoUrl || undefined}
                alt={brandName}
                imgProps={{ style: { objectFit: "contain" } }}
                sx={{
                  width: 36,
                  height: 36,
                  bgcolor: orgLogoUrl ? tokens.surface : brandAccent,
                  fontSize: 12,
                  fontWeight: 700,
                  borderRadius: "12px",
                  border: orgLogoUrl ? `1px solid ${tokens.border}` : "none",
                }}
                variant="rounded"
              >
                {initials(brandName)}
              </Avatar>
            </Box>
            <List dense>
              {visibleNav.map((item) => {
                const params = new URLSearchParams(location.search);
                const bucketParam = params.get("bucket");
                const typeParam = (params.get("type") || "storable").toLowerCase();
                const itemType = item.productType || "storable";
                const selected = item.module === "inventory"
                  ? location.pathname.startsWith("/app/inventory")
                    && (item.stockBucket
                      ? (bucketParam || "sales") === item.stockBucket
                      : workspaceMode !== "hybrid" || !bucketParam || bucketParam === "sales")
                    && typeParam === itemType
                  : location.pathname.startsWith(item.path);
                return (
                  <ListItemButton
                    key={`${item.path}:${item.stockBucket || ""}:${item.productType || ""}`}
                    selected={selected}
                    onClick={() => navigate(item.path)}
                    sx={{ justifyContent: "center", px: 1 }}
                    title={
                      item.productType === "service"
                        ? termServiceCatalog
                        : item.stockBucket === "materials"
                        ? termMaterials
                        : item.stockBucket === "sales"
                          ? "Inventory"
                          : (navLabels[item.module] || item.label)
                    }
                  >
                    <ListItemIcon sx={{ minWidth: 0, color: selected ? "primary.main" : tokens.muted }}>
                      {item.icon}
                    </ListItemIcon>
                  </ListItemButton>
                );
              })}
            </List>
          </Box>
        ) : (
          drawer
        )}
      </Drawer>

      <Box
        component="main"
        sx={{
          flexGrow: 1,
          p: { xs: 2, md: 2.5 },
          mt: isMobile ? 6 : 0,
          pb: isMobile ? 10 : 3,
          maxWidth: "100%",
          bgcolor: "background.default",
        }}
      >
        <Outlet />
      </Box>

      {isMobile && (
        <Paper
          sx={{
            position: "fixed",
            bottom: 0,
            left: 0,
            right: 0,
            zIndex: (t: Theme) => t.zIndex.appBar,
            borderTop: `1px solid ${tokens.border}`,
          }}
          elevation={0}
        >
          <BottomNavigation
            showLabels
            value={mobileIndex}
            onChange={(_: unknown, idx: number) => {
              const tab = mobileTabs[idx];
              if (tab.key === "more") setOpen(true);
              else navigate(tab.path);
            }}
            sx={{ bgcolor: tokens.nav }}
          >
            {mobileTabs.map((t) => (
              <BottomNavigationAction
                key={t.key}
                label={t.label}
                icon={
                  t.key === "dashboard" ? <DashboardOutlinedIcon />
                    : t.key === "sales" ? <PointOfSaleOutlinedIcon />
                      : t.key === "inventory" ? <Inventory2OutlinedIcon />
                        : <AppsIcon />
                }
              />
            ))}
          </BottomNavigation>
        </Paper>
      )}
    </Box>
  );
}
