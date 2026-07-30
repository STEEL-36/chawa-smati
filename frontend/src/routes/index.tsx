import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Suspense, lazy } from "react";
import { Box, CircularProgress } from "@mui/material";
import LandingPage from "@/pages/LandingPage";
import LoginPage from "@/pages/LoginPage";
import AppLayout from "@/layouts/AppLayout";
import ProtectedRoute from "@/routes/ProtectedRoute";

const ForgotPasswordPage = lazy(() => import("@/pages/ForgotPasswordPage"));
const ResetPasswordPage = lazy(() => import("@/pages/ResetPasswordPage"));
const RegisterPage = lazy(() => import("@/pages/RegisterPage"));
const OnboardingPage = lazy(() => import("@/pages/OnboardingPage"));
const DashboardPage = lazy(() => import("@/pages/DashboardPage"));
const InventoryPage = lazy(() => import("@/pages/InventoryPage"));
const SalesPage = lazy(() => import("@/pages/SalesPage"));
const ExpensesPage = lazy(() => import("@/pages/ExpensesPage"));
const InvoicesPage = lazy(() => import("@/pages/InvoicesPage"));
const AccountsPage = lazy(() => import("@/pages/AccountsPage"));
const CrmPage = lazy(() => import("@/pages/CrmPage"));
const HrPage = lazy(() => import("@/pages/HrPage"));
const UsersPage = lazy(() => import("@/pages/UsersPage"));
const DocumentsPage = lazy(() => import("@/pages/DocumentsPage"));
const ClaimsPage = lazy(() => import("@/pages/ClaimsPage"));
const SettingsPage = lazy(() => import("@/pages/SettingsPage"));
const ServicesPage = lazy(() => import("@/pages/ServicesPage"));
const RestaurantPage = lazy(() => import("@/pages/RestaurantPage"));
const ManagerPage = lazy(() => import("@/pages/ManagerPage"));
const PublicMenuPage = lazy(() => import("@/pages/PublicMenuPage"));
const InvoiceVerifyPage = lazy(() => import("@/pages/InvoiceVerifyPage"));
const LegacyRestaurantOrderRedirect = lazy(() => import("@/pages/LegacyRestaurantOrderRedirect"));
const ReportsPage = lazy(() => import("@/pages/ReportsPage"));
const PlatformLoginPage = lazy(() => import("@/pages/platform/PlatformLoginPage"));
const PlatformLayout = lazy(() => import("@/layouts/PlatformLayout"));
const PlatformProtectedRoute = lazy(() => import("@/routes/PlatformProtectedRoute"));
const PlatformDashboardPage = lazy(() => import("@/pages/platform/PlatformDashboardPage"));
const PlatformTenantsPage = lazy(() => import("@/pages/platform/PlatformTenantsPage"));
const PlatformTenantDetailPage = lazy(() => import("@/pages/platform/PlatformTenantDetailPage"));
const PlatformUsersPage = lazy(() => import("@/pages/platform/PlatformUsersPage"));
const PlatformPlansPage = lazy(() => import("@/pages/platform/PlatformPlansPage"));
const PlatformBillingPage = lazy(() => import("@/pages/platform/PlatformBillingPage"));
const PlatformSupportPage = lazy(() => import("@/pages/platform/PlatformSupportPage"));
const PlatformAuditPage = lazy(() => import("@/pages/platform/PlatformAuditPage"));
const PlatformSecurityPage = lazy(() => import("@/pages/platform/PlatformSecurityPage"));
const PlatformAnalyticsPage = lazy(() => import("@/pages/platform/PlatformAnalyticsPage"));
const PlatformBackupsPage = lazy(() => import("@/pages/platform/PlatformBackupsPage"));
const PlatformSystemPage = lazy(() => import("@/pages/platform/PlatformSystemPage"));
const PlatformImpersonationPage = lazy(() => import("@/pages/platform/PlatformImpersonationPage"));

function RouteFallback() {
  return (
    <Box sx={{ minHeight: "40vh", display: "grid", placeItems: "center" }}>
      <CircularProgress size={28} />
    </Box>
  );
}

export default function AppRoutes() {
  return (
    <BrowserRouter>
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/onboarding" element={<OnboardingPage />} />
          <Route path="/menu/:orgId/:tableSlug" element={<PublicMenuPage />} />
          <Route path="/verify/invoice/:orgId/:publicId" element={<InvoiceVerifyPage />} />
          <Route path="/restaurant-order/:orgId/:tableSlug/:token" element={<LegacyRestaurantOrderRedirect />} />
          <Route path="/platform/login" element={<PlatformLoginPage />} />
          <Route element={<PlatformProtectedRoute />}>
            <Route path="/platform" element={<PlatformLayout />}>
              <Route index element={<Navigate to="dashboard" replace />} />
              <Route path="dashboard" element={<PlatformDashboardPage />} />
              <Route path="tenants" element={<PlatformTenantsPage />} />
              <Route path="tenants/:id" element={<PlatformTenantDetailPage />} />
              <Route path="users" element={<PlatformUsersPage />} />
              <Route path="plans" element={<PlatformPlansPage />} />
              <Route path="subscriptions" element={<PlatformBillingPage />} />
              <Route path="billing" element={<PlatformBillingPage />} />
              <Route path="support" element={<PlatformSupportPage />} />
              <Route path="security" element={<PlatformSecurityPage />} />
              <Route path="analytics" element={<PlatformAnalyticsPage />} />
              <Route path="backups" element={<PlatformBackupsPage />} />
              <Route path="system" element={<PlatformSystemPage />} />
              <Route path="impersonation" element={<PlatformImpersonationPage />} />
              <Route path="audit" element={<PlatformAuditPage />} />
            </Route>
          </Route>
          <Route element={<ProtectedRoute />}>
            <Route path="/app" element={<AppLayout />}>
              <Route index element={<Navigate to="dashboard" replace />} />
              <Route path="dashboard" element={<DashboardPage />} />
              <Route path="manager" element={<ManagerPage />} />
              <Route path="inventory" element={<InventoryPage />} />
              <Route path="sales" element={<SalesPage />} />
              <Route path="crm" element={<CrmPage />} />
              <Route path="expenses" element={<ExpensesPage />} />
              <Route path="invoices" element={<InvoicesPage />} />
              <Route path="claims" element={<ClaimsPage />} />
              <Route path="accounts" element={<AccountsPage />} />
              <Route path="hr" element={<HrPage />} />
              <Route path="users" element={<UsersPage />} />
              <Route path="documents" element={<DocumentsPage />} />
              <Route path="restaurant" element={<RestaurantPage />} />
              <Route path="services" element={<ServicesPage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route path="reports" element={<ReportsPage />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
