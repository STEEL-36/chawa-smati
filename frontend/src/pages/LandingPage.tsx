import React, { useRef, useState } from "react";
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Box,
  Button,
  Container,
  Drawer,
  Grid2 as Grid,
  IconButton,
  List,
  ListItemButton,
  ListItemText,
  Stack,
  Typography,
  useMediaQuery,
  useTheme,
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import QueryStatsOutlinedIcon from "@mui/icons-material/QueryStatsOutlined";
import Inventory2OutlinedIcon from "@mui/icons-material/Inventory2Outlined";
import ReceiptLongOutlinedIcon from "@mui/icons-material/ReceiptLongOutlined";
import PointOfSaleIcon from "@mui/icons-material/PointOfSale";
import AccountBalanceOutlinedIcon from "@mui/icons-material/AccountBalanceOutlined";
import GroupsOutlinedIcon from "@mui/icons-material/GroupsOutlined";
import MenuIcon from "@mui/icons-material/Menu";
import CloseIcon from "@mui/icons-material/Close";
import { Link as RouterLink } from "react-router-dom";
import { brandOrange } from "@/theme";
import BrandLogo from "@/components/BrandLogo";

/** Marketing identity from ui/landing.py (copy only). */
const LANDING_PRODUCT = "TibaERP";
const LANDING_TAGLINE = "Cloud ERP for finance, operations, and growth";
const PRIMARY_CTA = "Start Free Trial";

const FEATURES = [
  {
    eyebrow: "Business Intelligence",
    title: "Turn Operational Data into Executive Insight",
    desc: "Finance leaders move beyond static spreadsheets to live dashboards on revenue, profitability, cash flow, and branch performance—supporting faster, evidence-based decisions.",
    icon: QueryStatsOutlinedIcon,
  },
  {
    eyebrow: "Inventory & Warehousing",
    title: "Complete Stock Visibility Across Every Location",
    desc: "Monitor stock levels, transfers, and replenishment across warehouses and branches with real-time accuracy—reducing stock-outs, overstock, and write-offs.",
    icon: Inventory2OutlinedIcon,
  },
  {
    eyebrow: "Financial Documents",
    title: "Professional Invoicing with Faster Collections",
    desc: "Issue branded invoices with your business details, track payment status, and maintain an audit-ready document trail connected to accounts receivable.",
    icon: ReceiptLongOutlinedIcon,
  },
  {
    eyebrow: "Point of Sale",
    title: "High-Throughput Checkout Without Backend Friction",
    desc: "Process sales at speed with POS that syncs instantly to inventory and accounting—supporting cash, card, and mobile money across terminals and branches.",
    icon: PointOfSaleIcon,
  },
  {
    eyebrow: "Accounting & Finance",
    title: "Financial Control from General Ledger to Close",
    desc: "Manage chart of accounts, journal entries, expenses, and payables in one ledger—shortening close cycles and improving compliance readiness.",
    icon: AccountBalanceOutlinedIcon,
  },
  {
    eyebrow: "HR & Administration",
    title: "Workforce Operations with Governance Built In",
    desc: "Coordinate employees, leave, payroll inputs, and role-based access with permissions and audit logs designed for regulated, multi-site organizations.",
    icon: GroupsOutlinedIcon,
  },
];

const PLANS = [
  {
    name: "Starter",
    price: "15 Days free access",
    detail: "Full system access",
    modules: "All modules",
    cta: PRIMARY_CTA,
  },
  {
    name: "Growth",
    price: "TZS 25,000 / month",
    detail: "Full system access",
    modules: "All modules",
    cta: PRIMARY_CTA,
  },
  {
    name: "Enterprise",
    price: "Custom",
    detail: "Multi-company & multi-branch governance",
    modules: "Advanced security · BI · dedicated support",
    cta: "Contact Sales",
  },
];

const FAQ = [
  {
    q: "How long does implementation take?",
    a: "Most organizations begin with core modules—sales, inventory, and finance—within days. Phased rollouts for HR, procurement, and multi-branch operations typically follow over 2–6 weeks with guided onboarding.",
  },
  {
    q: "Can we migrate existing business data?",
    a: "Yes. Import products, customers, opening balances, and chart-of-accounts structures during setup. Our team supports structured migration from spreadsheets and legacy SQLite exports.",
  },
  {
    q: "How is data secured in the cloud?",
    a: "Role-based permissions, audit logs, HTTPS encryption, and production-grade PostgreSQL hosting. Sensitive actions require authorized roles; activity is traceable for compliance reviews.",
  },
  {
    q: "Are automatic backups included?",
    a: "Production deployments include scheduled database backups and recovery procedures. Your operational data is protected against accidental loss and hardware failure.",
  },
  {
    q: "Does TibaERP support multiple branches?",
    a: "Yes. Manage inventory, sales, and financial reporting across branches and warehouses from one platform—with consolidated dashboards and branch-level drill-down.",
  },
  {
    q: "Can we customize workflows and permissions?",
    a: "Administrators configure role-based access, approval routing, expense limits, and module visibility per team—without changing the core ERP architecture.",
  },
  {
    q: "Is mobile access available?",
    a: "The interface adapts to phone, tablet, and desktop browsers. Field teams and managers can review KPIs, approve requests, and monitor operations from any device on your network.",
  },
  {
    q: "What support is available?",
    a: "Email and in-app guidance for all plans. Enterprise customers receive priority onboarding, dedicated support channels, and implementation assistance for complex deployments.",
  },
];

const PARTNERS = [
  {
    title: "Real-Time Collaboration",
    desc: "Sales, warehouse, and finance teams work from the same live data—no duplicate entry or conflicting numbers.",
  },
  {
    title: "Operational Automation",
    desc: "Standardize purchase orders, stock movements, invoicing, and approvals with workflow controls that scale.",
  },
  {
    title: "Executive Decision Support",
    desc: "Leadership dashboards surface revenue, cash flow, and inventory KPIs before variances reach the month-end close.",
  },
];

const STORIES = [
  {
    company: "Albertho Stationary",
    title: "Inventory accuracy rose from 81% to 98% in 90 days",
    desc: "After consolidating 38 stores onto TibaERP, stock variances dropped sharply and regional managers gained same-day visibility into sales and replenishment.",
  },
  {
    company: "Msumari Hardware",
    title: "Month-end close shortened from 9 days to 3",
    desc: "Finance replaced parallel spreadsheets with one ledger, automated expense approvals, and executive dashboards—freeing the team for analysis instead of reconciliation.",
  },
  {
    company: "Coastal Logistics Ltd",
    title: "Reporting time cut by 70% across 6 branches",
    desc: "Unified purchasing, warehousing, and invoicing eliminated duplicate data entry. Leadership now reviews branch KPIs in a single analytics workspace each morning.",
  },
];

const SUITE_TABS = {
  pos: {
    title: "Point of Sale Built for High-Volume Retail",
    desc: "Eliminate checkout bottlenecks with multi-terminal POS, offline resilience, and instant sync to inventory and accounting—so every sale updates stock, revenue, and cash position in real time.",
    label: "Point of Sale",
    m1: ["TZS 428M", "Daily Sales", "+18.4%"],
    m2: ["1,284", "Transactions", "Same-day"],
    m3: ["98.2%", "Stock Accuracy", "All branches"],
  },
  erp: {
    title: `${LANDING_PRODUCT}: One System for Every Department`,
    desc: "Replace disconnected spreadsheets with a single cloud ERP for purchasing, warehousing, accounting, HR, and approvals—standardized workflows, audit-ready records, and leadership visibility from day one.",
    label: "Executive Dashboard",
    m1: ["37.0%", "Net Margin", "+3.1 pts"],
    m2: ["12", "Active Branches", "Unified"],
    m3: ["20 hrs", "Reporting Time Saved", "Per week"],
  },
  ecom: {
    title: "Business Intelligence for Faster Decisions",
    desc: "Move from static reports to live executive dashboards—track revenue, cash flow, inventory performance, and team productivity with KPIs that surface what needs attention before it becomes a problem.",
    label: "Analytics & KPIs",
    m1: ["24/7", "Live Dashboards", "Always current"],
    m2: ["3x", "Faster Close", "Month-end"],
    m3: ["99.1%", "Data Integrity", "Audit ready"],
  },
} as const;

type SuiteKey = keyof typeof SUITE_TABS;

function MetricCard({ value, label, hint }: { value: string; label: string; hint: string }) {
  return (
    <Box
      sx={{
        p: { xs: 1.25, sm: 1.75 },
        border: 1,
        borderColor: "divider",
        borderRadius: "16px",
        bgcolor: "background.paper",
        height: "100%",
        boxShadow: "0 1px 3px rgba(15,23,42,0.06)",
        transition: "transform 0.2s, box-shadow 0.2s",
        "&:hover": { transform: "translateY(-2px)", boxShadow: "0 8px 24px rgba(15,23,42,0.08)" },
      }}
    >
      <Typography sx={{ fontWeight: 600, fontSize: { xs: 16, sm: 20, md: 24 }, lineHeight: 1.2, wordBreak: "break-word" }}>
        {value}
      </Typography>
      <Typography sx={{ fontSize: 11, color: "text.secondary", mt: 0.5, lineHeight: 1.2 }}>{label}</Typography>
      <Typography sx={{ fontSize: 11, color: "primary.main", fontWeight: 600, mt: 0.25 }}>{hint}</Typography>
    </Box>
  );
}

const SUITE_SNAP: Record<SuiteKey, string> = {
  pos: "/landing/hero_pos.png",
  erp: "/landing/hero_erp.png",
  ecom: "/landing/hero_ecom.png",
};

const FEATURE_SNAP: Record<string, string> = {
  "Business Intelligence": "/landing/feature_reports.png",
  "Inventory & Warehousing": "/landing/feature_inventory.png",
  "Financial Documents": "/landing/feature_invoices.png",
  "Point of Sale": "/landing/feature_pos.png",
  "Accounting & Finance": "/landing/feature_accounting.png",
  "HR & Administration": "/landing/feature_hr.png",
};

/** Product preview: desktop snap + real mobile app screenshot. */
function DeviceMockup({
  compact,
  tabletSrc = "/landing/hero_erp.png",
  phoneSrc = "/landing/hero_phone.png",
}: {
  compact: boolean;
  tabletSrc?: string;
  phoneSrc?: string;
}) {
  const tabletW = compact ? 320 : 520;
  const tabletH = compact ? 210 : 300;
  const phoneW = compact ? 118 : 142;
  const phoneH = Math.round(phoneW * (19.5 / 9));
  const liftShadow = "0 16px 48px rgba(15,23,42,0.18)";

  return (
    <Box
      sx={{
        position: "relative",
        width: tabletW + phoneW * 0.55,
        mx: "auto",
        mt: 1.5,
        mb: 1,
        height: Math.max(tabletH + 8, phoneH),
      }}
    >
      <Box
        sx={{
          position: "absolute",
          left: 0,
          top: 0,
          width: tabletW,
          height: tabletH,
          bgcolor: "#0F172A",
          border: "1px solid",
          borderColor: "divider",
          borderRadius: "14px",
          boxShadow: liftShadow,
          overflow: "hidden",
        }}
      >
        <Box
          component="img"
          src={tabletSrc}
          alt="TibaERP dashboard"
          loading="eager"
          sx={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition: "top left",
            display: "block",
          }}
        />
      </Box>

      <Box
        sx={{
          position: "absolute",
          right: 0,
          bottom: 0,
          width: phoneW,
          height: phoneH,
          bgcolor: "#0B1220",
          border: "3px solid #1e293b",
          borderRadius: `${Math.round(phoneW * 0.18)}px`,
          boxShadow: liftShadow,
          overflow: "hidden",
          p: "3px",
          boxSizing: "border-box",
        }}
      >
        <Box
          sx={{
            width: "100%",
            height: "100%",
            borderRadius: `${Math.round(phoneW * 0.14)}px`,
            overflow: "hidden",
            bgcolor: "#F8FAFC",
          }}
        >
          <Box
            component="img"
            src={phoneSrc}
            alt="TibaERP mobile dashboard"
            loading="lazy"
            sx={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              objectPosition: "top center",
              display: "block",
            }}
          />
        </Box>
      </Box>
    </Box>
  );
}

function FeaturePreview({ eyebrow }: { eyebrow: string }) {
  const [imgError, setImgError] = useState(false);
  const src = FEATURE_SNAP[eyebrow];
  return (
    <Box
      sx={{
        height: 140,
        borderRadius: "12px",
        border: "1px solid",
        borderColor: "divider",
        overflow: "hidden",
        bgcolor: "#EEF2F6",
        mb: 1.25,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        boxShadow: "0 1px 3px rgba(15,23,42,0.05)",
      }}
    >
      {src && !imgError ? (
        <Box
          component="img"
          src={src}
          alt={eyebrow}
          loading="lazy"
          onError={() => setImgError(true)}
          sx={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition: "top center",
          }}
        />
      ) : (
        <Box sx={{ p: 2, textAlign: "center" }}>
          <Typography color="primary.main" sx={{ fontSize: 12, fontWeight: 700 }}>
            {eyebrow}
          </Typography>
          <Typography color="text.secondary" sx={{ fontSize: 11, mt: 0.5 }}>
            Interactive ERP Module Preview
          </Typography>
        </Box>
      )}
    </Box>
  );
}

/** Mirrors ui/landing.py structure, hero mockup, product suite, and final CTA. */
export default function LandingPage() {
  const theme = useTheme();
  const compact = useMediaQuery(theme.breakpoints.down("md"));
  const [mobileOpen, setMobileOpen] = useState(false);
  const featuresRef = useRef<HTMLDivElement>(null);
  const pricingRef = useRef<HTMLDivElement>(null);
  const partnersRef = useRef<HTMLDivElement>(null);
  const customerRef = useRef<HTMLDivElement>(null);
  const contactRef = useRef<HTMLDivElement>(null);
  const productsRef = useRef<HTMLDivElement>(null);
  const [suiteKey, setSuiteKey] = useState<SuiteKey>("pos");
  const suite = SUITE_TABS[suiteKey];

  const navItems = [
    ["Products", productsRef],
    ["Partners", partnersRef],
    ["Features", featuresRef],
    ["Pricing", pricingRef],
    ["Customer", customerRef],
    ["Contact", contactRef],
  ] as const;

  const scrollTo = (ref: { readonly current: HTMLDivElement | null } | React.RefObject<HTMLDivElement | null>) => {
    ref.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const sectionPy = { xs: 4, md: 7 };
  const sectionPx = { xs: 2, md: 3 };

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "background.default" }}>
      {/* Nav — Flet: logo left, links, single CTA */}
      <Box
        component="header"
        sx={{
          borderBottom: 1,
          borderColor: "divider",
          bgcolor: "background.paper",
          position: "sticky",
          top: 0,
          zIndex: 10,
        }}
      >
        <Container maxWidth="lg" sx={{ px: sectionPx }}>
          <Stack
            direction="row"
            alignItems="center"
            justifyContent="space-between"
            sx={{ py: 1.75, gap: 2 }}
            flexWrap="wrap"
          >
            <BrandLogo width={132} height={36} />
            <Stack direction="row" spacing={0.5} alignItems="center" flexWrap="wrap" useFlexGap>
              {navItems.map(([label, ref]) => (
                <Button key={label} size="small" sx={{ color: "text.secondary", display: { xs: "none", md: "inline-flex" } }} onClick={() => scrollTo(ref)}>
                  {label}
                </Button>
              ))}
              <Button component={RouterLink} to="/login" size="small" sx={{ color: "text.secondary" }}>
                Sign In
              </Button>
              <Button
                component={RouterLink}
                to="/register"
                variant="contained"
                size="small"
                sx={{ borderRadius: "10px", px: 2 }}
              >
                {PRIMARY_CTA}
              </Button>
              <IconButton
                color="inherit"
                aria-label="open drawer"
                edge="end"
                onClick={() => setMobileOpen(!mobileOpen)}
                sx={{ display: { md: "none" } }}
              >
                {mobileOpen ? <CloseIcon /> : <MenuIcon />}
              </IconButton>
            </Stack>
          </Stack>
        </Container>
      </Box>

      {/* Mobile Drawer */}
      <Drawer
        variant="temporary"
        open={mobileOpen}
        onClose={() => setMobileOpen(false)}
        ModalProps={{ keepMounted: true }}
        sx={{
          display: { xs: "block", md: "none" },
          "& .MuiDrawer-paper": { boxSizing: "border-box", width: 240 },
        }}
      >
        <Box sx={{ p: 2 }}>
          <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
            <BrandLogo width={110} height={30} />
            <IconButton onClick={() => setMobileOpen(false)}>
              <CloseIcon />
            </IconButton>
          </Stack>
          <List>
            {navItems.map(([label, ref]) => (
              <ListItemButton
                key={label}
                onClick={() => {
                  setMobileOpen(false);
                  scrollTo(ref);
                }}
              >
                <ListItemText primary={label} />
              </ListItemButton>
            ))}
          </List>
        </Box>
      </Drawer>

      {/* Hero — Flet centered narrative + device mockup + metrics */}
      <Box sx={{ py: sectionPy, px: sectionPx, bgcolor: "background.default" }}>
        <Container maxWidth="md">
          <Stack spacing={2} alignItems="center" textAlign="center">
            <Typography
              component="h1"
              sx={{
                fontWeight: 700,
                fontSize: { xs: 28, sm: 36, md: 44 },
                lineHeight: 1.15,
                maxWidth: 720,
              }}
            >
              One Intelligent{" "}
              <Box component="span" sx={{ color: "primary.main" }}>Cloud ERP</Box>{" "}
              for Your Entire{" "}
              <Box component="span" sx={{ color: "primary.main" }}>Organization</Box>
            </Typography>

            <Typography color="text.secondary" sx={{ maxWidth: 640, fontSize: { xs: 13, md: 15 } }}>
              {LANDING_PRODUCT} unifies sales, inventory, finance, HR, procurement, and reporting
              in a single secure cloud platform—giving leaders real-time visibility and teams
              one source of truth across every branch.
            </Typography>

            <Typography color="text.secondary" sx={{ fontSize: { xs: 11, md: 12 } }}>
              Enterprise-grade cloud ERP · Role-based security · Built for multi-branch operations
            </Typography>

            <Button
              component={RouterLink}
              to="/register"
              variant="contained"
              size="large"
              sx={{ px: 4, py: 1.5, borderRadius: "10px", mt: 0.5 }}
            >
              {PRIMARY_CTA}
            </Button>

            <Button component={RouterLink} to="/login" variant="text" sx={{ color: "text.secondary" }}>
              Sign In
            </Button>

            <DeviceMockup compact={compact} tabletSrc="/landing/hero_erp.png" />

            {!compact && (
              <Grid container spacing={1.25} sx={{ mt: 1, maxWidth: 900 }}>
                <Grid size={{ xs: 12, md: 4 }}><MetricCard value="TZS 237M" label="Revenue Tracked" hint="+22% YoY" /></Grid>
                <Grid size={{ xs: 12, md: 4 }}><MetricCard value="98.2%" label="Inventory Accuracy" hint="All sites" /></Grid>
                <Grid size={{ xs: 12, md: 4 }}><MetricCard value="< 4 hrs" label="Month-End Close" hint="Finance" /></Grid>
              </Grid>
            )}
          </Stack>
        </Container>
      </Box>

      {/* Product suite — Flet split layout */}
      <Box ref={productsRef} sx={{ py: sectionPy, px: sectionPx, bgcolor: "background.default" }}>
        <Container maxWidth="lg">
          <Stack spacing={2.5} alignItems="center" textAlign="center" sx={{ mb: 3 }}>
            <Typography sx={{ fontWeight: 600, fontSize: { xs: 28, md: 40 }, maxWidth: 800, lineHeight: 1.2 }}>
              Every Department. One Connected Platform.
            </Typography>
            <Typography color="text.secondary" sx={{ maxWidth: 720, fontSize: 13 }}>
              TibaERP links sales floors, warehouses, finance, HR, and leadership
              in one centralized ecosystem—eliminating silos, manual handoffs, and delayed decisions.
            </Typography>
            <Stack direction="row" spacing={1} flexWrap="wrap" justifyContent="center" useFlexGap>
              {([
                ["pos", "Point of Sale"],
                ["erp", "Operations"],
                ["ecom", "Analytics"],
              ] as const).map(([key, label]) => (
                <Button
                  key={key}
                  size="small"
                  variant={suiteKey === key ? "contained" : "outlined"}
                  onClick={() => setSuiteKey(key)}
                  sx={{
                    borderRadius: "24px",
                    textTransform: "none",
                    px: 2.25,
                    py: 1,
                    fontWeight: suiteKey === key ? 700 : 400,
                  }}
                >
                  {label}
                </Button>
              ))}
            </Stack>
          </Stack>

          <Grid container spacing={2} alignItems="stretch">
            <Grid size={{ xs: 12, md: 6 }}>
              <Stack spacing={1.5} sx={{ height: "100%", justifyContent: "center", textAlign: { xs: "center", md: "left" } }}>
                <Typography sx={{ fontWeight: 600, fontSize: { xs: 22, md: 28 }, lineHeight: 1.25 }}>
                  {suite.title}
                </Typography>
                <Typography color="text.secondary" sx={{ fontSize: 14 }}>
                  {suite.desc}
                </Typography>
                <Box>
                  <Button
                    component={RouterLink}
                    to="/register"
                    variant="contained"
                    sx={{ borderRadius: "10px", mt: 1 }}
                  >
                    {PRIMARY_CTA}
                  </Button>
                </Box>
              </Stack>
            </Grid>
            <Grid size={{ xs: 12, md: 6 }}>
              <Box
                sx={{
                  height: { xs: 260, md: 320 },
                  borderRadius: "16px",
                  bgcolor: "#0F172A",
                  border: 1,
                  borderColor: "divider",
                  overflow: "hidden",
                  boxShadow: "0 12px 40px rgba(15,23,42,0.14)",
                }}
              >
                <Box
                  component="img"
                  key={suiteKey}
                  src={SUITE_SNAP[suiteKey]}
                  alt={suite.label}
                  loading="lazy"
                  sx={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    objectPosition: "top left",
                    display: "block",
                  }}
                />
              </Box>
              <Grid container spacing={1} sx={{ mt: 1.25 }}>
                <Grid size={4}><MetricCard value={suite.m1[0]} label={suite.m1[1]} hint={suite.m1[2]} /></Grid>
                <Grid size={4}><MetricCard value={suite.m2[0]} label={suite.m2[1]} hint={suite.m2[2]} /></Grid>
                <Grid size={4}><MetricCard value={suite.m3[0]} label={suite.m3[1]} hint={suite.m3[2]} /></Grid>
              </Grid>
            </Grid>
          </Grid>
        </Container>
      </Box>

      {/* Partners / ecosystem */}
      <Box ref={partnersRef} sx={{ bgcolor: "action.hover", py: sectionPy, px: sectionPx }}>
        <Container maxWidth="lg">
          <Stack spacing={2} alignItems="center" textAlign="center" sx={{ mb: 4 }}>
            <Typography sx={{ fontWeight: 600, fontSize: { xs: 26, md: 32 }, maxWidth: 720 }}>
              Connect Every Workflow in One Ecosystem
            </Typography>
            <Typography color="text.secondary" sx={{ maxWidth: 720, fontSize: 14 }}>
              {LANDING_PRODUCT} centralizes information across departments—automating approvals,
              reducing manual reconciliation, and giving teams a shared operational picture in real time.
            </Typography>
          </Stack>
          <Grid container spacing={2}>
            {PARTNERS.map((p) => (
              <Grid size={{ xs: 12, md: 4 }} key={p.title}>
                <Box
                  sx={{
                    p: 2.5,
                    height: "100%",
                    border: 1,
                    borderColor: "divider",
                    borderRadius: "16px",
                    bgcolor: "background.paper",
                    boxShadow: "0 1px 3px rgba(15,23,42,0.06)",
                    transition: "transform 0.2s",
                    "&:hover": { transform: "translateY(-2px)" },
                  }}
                >
                  <Typography sx={{ fontWeight: 600, fontSize: 16, mb: 1 }}>{p.title}</Typography>
                  <Typography variant="body2" color="text.secondary">{p.desc}</Typography>
                </Box>
              </Grid>
            ))}
          </Grid>
        </Container>
      </Box>

      {/* Features — Flet cards with preview strip */}
      <Box ref={featuresRef} sx={{ bgcolor: "background.paper", py: sectionPy, px: sectionPx }}>
        <Container maxWidth="lg">
          <Stack spacing={2} alignItems="center" textAlign="center" sx={{ mb: 4 }}>
            <Box
              sx={{
                px: 1.5,
                py: 0.75,
                borderRadius: "20px",
                bgcolor: "action.hover",
                color: brandOrange,
                fontSize: 12,
                fontWeight: 600,
              }}
            >
              Enterprise Modules
            </Box>
            <Typography sx={{ fontWeight: 600, fontSize: { xs: 28, md: 40 }, maxWidth: 720 }}>
              Built for How Enterprises Actually Operate
            </Typography>
            <Typography color="text.secondary" sx={{ maxWidth: 640, fontSize: 13 }}>
              Each module solves a specific operational challenge—stock visibility, financial control,
              workforce management, and customer relationships—within one cloud ERP platform.
            </Typography>
          </Stack>
          <Grid container spacing={2}>
            {FEATURES.map((f) => (
              <Grid size={{ xs: 12, md: 4 }} key={f.title}>
                <Box
                  sx={{
                    p: 2,
                    height: "100%",
                    border: 1,
                    borderColor: "divider",
                    borderRadius: "16px",
                    bgcolor: "background.default",
                    boxShadow: "0 1px 3px rgba(15,23,42,0.05)",
                    transition: "transform 0.2s, box-shadow 0.2s",
                    "&:hover": { transform: "translateY(-3px)", boxShadow: "0 10px 28px rgba(15,23,42,0.08)" },
                  }}
                >
                  <FeaturePreview eyebrow={f.eyebrow} />
                  <Typography sx={{ color: brandOrange, fontSize: 11, fontWeight: 600, mb: 1 }}>
                    {f.eyebrow}
                  </Typography>
                  <Typography sx={{ fontWeight: 600, fontSize: 16, mb: 1 }}>{f.title}</Typography>
                  <Typography variant="body2" color="text.secondary" sx={{ fontSize: 12 }}>{f.desc}</Typography>
                </Box>
              </Grid>
            ))}
          </Grid>
        </Container>
      </Box>

      {/* Pricing */}
      <Box ref={pricingRef} sx={{ py: sectionPy, px: sectionPx }}>
        <Container maxWidth="lg">
          <Stack spacing={2} alignItems="center" textAlign="center" sx={{ mb: 4 }}>
            <Box
              sx={{
                px: 1.5,
                py: 0.75,
                borderRadius: "20px",
                bgcolor: "action.hover",
                color: brandOrange,
                fontSize: 12,
                fontWeight: 600,
              }}
            >
              Pricing
            </Box>
            <Typography sx={{ fontWeight: 600, fontSize: { xs: 28, md: 40 } }}>
              Plans That Scale With Your Organization
            </Typography>
            <Typography color="text.secondary" sx={{ maxWidth: 640, fontSize: 13 }}>
              Start with core ERP modules and expand into finance, HR, analytics, and multi-branch
              governance as your operations grow. Every plan includes a free trial.
            </Typography>
          </Stack>
          <Grid container spacing={2} justifyContent="center">
            {PLANS.map((p) => (
              <Grid size={{ xs: 12, sm: 4 }} key={p.name}>
                <Box
                  sx={{
                    p: 3,
                    height: "100%",
                    border: 1,
                    borderColor: p.name === "Growth" ? "primary.main" : "divider",
                    borderRadius: "16px",
                    bgcolor: "background.paper",
                  }}
                >
                  <Typography sx={{ fontWeight: 600, fontSize: 18 }}>{p.name}</Typography>
                  <Typography sx={{ color: "primary.main", fontWeight: 600, fontSize: 24, my: 1 }}>
                    {p.price}
                  </Typography>
                  <Typography color="text.secondary" sx={{ fontSize: 12, mb: 0.5 }}>{p.detail}</Typography>
                  <Typography color="text.secondary" sx={{ fontSize: 12, mb: 2 }}>{p.modules}</Typography>
                  {p.cta === "Contact Sales" ? (
                    <Button variant="outlined" fullWidth sx={{ borderRadius: "12px" }} onClick={() => scrollTo(contactRef)}>
                      Contact Sales
                    </Button>
                  ) : (
                    <Button component={RouterLink} to="/register" variant="contained" fullWidth sx={{ borderRadius: "12px" }}>
                      {PRIMARY_CTA}
                    </Button>
                  )}
                </Box>
              </Grid>
            ))}
          </Grid>
        </Container>
      </Box>

      {/* Customer stories */}
      <Box ref={customerRef} sx={{ py: sectionPy, px: sectionPx, bgcolor: "background.default" }}>
        <Container maxWidth="lg">
          <Stack spacing={2} alignItems="center" textAlign="center" sx={{ mb: 4 }}>
            <Box
              sx={{
                px: 1.5,
                py: 0.75,
                borderRadius: "20px",
                bgcolor: "action.hover",
                color: brandOrange,
                fontSize: 12,
                fontWeight: 600,
              }}
            >
              Customer Stories
            </Box>
            <Typography sx={{ fontWeight: 600, fontSize: { xs: 28, md: 34 }, maxWidth: 720 }}>
              Proven Results Across Industries
            </Typography>
            <Typography color="text.secondary" sx={{ maxWidth: 720, fontSize: 14 }}>
              Operations leaders deploy {LANDING_PRODUCT} to reduce manual work, improve financial
              visibility, and standardize processes across branches—with measurable outcomes.
            </Typography>
          </Stack>
          <Grid container spacing={2}>
            {STORIES.map((s) => (
              <Grid size={{ xs: 12, md: 4 }} key={s.company}>
                <Box sx={{ p: 2.5, height: "100%", border: 1, borderColor: "divider", borderRadius: "16px", bgcolor: "background.paper" }}>
                  <Typography sx={{ color: brandOrange, fontSize: 11, fontWeight: 600, mb: 1 }}>{s.company}</Typography>
                  <Typography sx={{ fontWeight: 600, fontSize: 16, mb: 1 }}>{s.title}</Typography>
                  <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>{s.desc}</Typography>
                  <Button size="small" onClick={() => scrollTo(contactRef)}>Talk to sales</Button>
                </Box>
              </Grid>
            ))}
          </Grid>
        </Container>
      </Box>

      {/* FAQ */}
      <Box sx={{ bgcolor: "background.paper", py: sectionPy, px: sectionPx }}>
        <Container maxWidth="md">
          <Stack spacing={2} alignItems="center" textAlign="center" sx={{ mb: 3 }}>
            <Box
              sx={{
                px: 1.5,
                py: 0.75,
                borderRadius: "20px",
                bgcolor: "action.hover",
                color: brandOrange,
                fontSize: 12,
                fontWeight: 600,
              }}
            >
              FAQs
            </Box>
            <Typography sx={{ fontWeight: 600, fontSize: { xs: 28, md: 34 } }}>
              Frequently Asked Questions
            </Typography>
            <Typography color="text.secondary" sx={{ fontSize: 14 }}>
              Answers about {LANDING_PRODUCT}
            </Typography>
          </Stack>
          {FAQ.map((item) => (
            <Accordion
              key={item.q}
              disableGutters
              elevation={0}
              sx={{ borderBottom: 1, borderColor: "divider", bgcolor: "transparent" }}
            >
              <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                <Typography fontWeight={600}>{item.q}</Typography>
              </AccordionSummary>
              <AccordionDetails>
                <Typography variant="body2" color="text.secondary">{item.a}</Typography>
              </AccordionDetails>
            </Accordion>
          ))}
        </Container>
      </Box>

      {/* Contact */}
      <Box ref={contactRef} sx={{ py: sectionPy, px: sectionPx, bgcolor: "background.paper", borderTop: 1, borderBottom: 1, borderColor: "divider" }}>
        <Container maxWidth="md">
          <Stack spacing={2} alignItems="center" textAlign="center" sx={{ mb: 3 }}>
            <Box
              sx={{
                px: 1.5,
                py: 0.75,
                borderRadius: "20px",
                bgcolor: "action.hover",
                color: brandOrange,
                fontSize: 12,
                fontWeight: 600,
              }}
            >
              Contact
            </Box>
            <Typography sx={{ fontWeight: 600, fontSize: { xs: 28, md: 34 } }}>
              Talk to our team
            </Typography>
            <Typography color="text.secondary" sx={{ maxWidth: 640, fontSize: 14 }}>
              Questions about {LANDING_PRODUCT}, pricing, or enterprise rollout?
              Reach sales or support — we respond within one business day.
            </Typography>
          </Stack>
          <Grid container spacing={2} sx={{ mb: 3 }}>
            {[
              { label: "Sales", value: "sales@tibaerp.com" },
              { label: "Support", value: "support@tibaerp.com" },
              { label: "Phone", value: "+255 760 483 435" },
              { label: "Office", value: "Dar es Salaam, Tanzania" },
            ].map((c) => (
              <Grid size={{ xs: 12, sm: 6 }} key={c.label}>
                <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: "12px", textAlign: "left" }}>
                  <Typography sx={{ fontWeight: 600, fontSize: 14 }}>{c.label}</Typography>
                  <Typography color="text.secondary" sx={{ fontSize: 13 }}>{c.value}</Typography>
                </Box>
              </Grid>
            ))}
          </Grid>
          <Stack direction="row" spacing={1} justifyContent="center" flexWrap="wrap" useFlexGap>
            <Button variant="outlined" href="mailto:sales@tibaerp.com" sx={{ borderRadius: "12px" }}>
              Email sales
            </Button>
            <Button component={RouterLink} to="/register" variant="contained" sx={{ borderRadius: "12px" }}>
              {PRIMARY_CTA}
            </Button>
          </Stack>
        </Container>
      </Box>

      {/* Final CTA — Flet final_cta */}
      <Container maxWidth="lg" sx={{ px: sectionPx, pb: 4, pt: 2 }}>
        <Box
          sx={{
            border: 1,
            borderColor: "divider",
            borderRadius: "18px",
            bgcolor: "background.paper",
            py: { xs: 4, md: 5.25 },
            px: { xs: 2.5, md: 3.5 },
            textAlign: "center",
          }}
        >
          <Typography sx={{ fontWeight: 600, fontSize: { xs: 24, md: 32 }, mb: 1.5 }}>
            Modernize operations. Scale with confidence.
          </Typography>
          <Typography color="text.secondary" sx={{ maxWidth: 640, mx: "auto", fontSize: 14, mb: 2.5 }}>
            Deploy {LANDING_PRODUCT} as your single source of truth—unifying finance, inventory,
            HR, and customer operations on a secure, scalable cloud ERP built for growing enterprises.
          </Typography>
          <Stack direction="row" spacing={1.25} justifyContent="center" flexWrap="wrap" useFlexGap>
            <Button component={RouterLink} to="/register" variant="contained" sx={{ borderRadius: "12px", px: 3 }}>
              {PRIMARY_CTA}
            </Button>
            <Button component={RouterLink} to="/login" variant="outlined" sx={{ borderRadius: "12px", px: 3 }}>
              Sign In
            </Button>
          </Stack>
        </Box>
      </Container>

      {/* Footer */}
      <Box component="footer" sx={{ py: 3, borderTop: 1, borderColor: "divider", bgcolor: "background.paper" }}>
        <Container maxWidth="lg" sx={{ px: sectionPx }}>
          <Stack
            direction={{ xs: "column", sm: "row" }}
            alignItems="center"
            justifyContent="space-between"
            spacing={2}
          >
            <Stack spacing={0.5} alignItems={{ xs: "center", sm: "flex-start" }}>
              <BrandLogo width={110} height={30} />
              <Typography color="text.secondary" sx={{ fontSize: 11 }}>
                {LANDING_TAGLINE}
              </Typography>
              <Typography color="text.secondary" sx={{ fontSize: 11 }}>
                © {new Date().getFullYear()} {LANDING_PRODUCT}. All rights reserved.
              </Typography>
            </Stack>
            <Button component={RouterLink} to="/register" variant="contained" size="small" sx={{ borderRadius: "12px" }}>
              {PRIMARY_CTA}
            </Button>
          </Stack>
        </Container>
      </Box>
    </Box>
  );
}
