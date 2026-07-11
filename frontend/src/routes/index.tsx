import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "@/layouts/AppLayout";
import ProtectedRoute from "@/routes/ProtectedRoute";
import LandingPage from "@/pages/LandingPage";
import LoginPage from "@/pages/LoginPage";
import ForgotPasswordPage from "@/pages/ForgotPasswordPage";
import ResetPasswordPage from "@/pages/ResetPasswordPage";
import RegisterPage from "@/pages/RegisterPage";
import OnboardingPage from "@/pages/OnboardingPage";
import DashboardPage from "@/pages/DashboardPage";
import InventoryPage from "@/pages/InventoryPage";
import SalesPage from "@/pages/SalesPage";
import ExpensesPage from "@/pages/ExpensesPage";
import InvoicesPage from "@/pages/InvoicesPage";
import AccountsPage from "@/pages/AccountsPage";
import CrmPage from "@/pages/CrmPage";
import HrPage from "@/pages/HrPage";
import UsersPage from "@/pages/UsersPage";
import DocumentsPage from "@/pages/DocumentsPage";
import ClaimsPage from "@/pages/ClaimsPage";
import SettingsPage from "@/pages/SettingsPage";
import RestaurantPage from "@/pages/RestaurantPage";
import ManagerPage from "@/pages/ManagerPage";
import PublicMenuPage from "@/pages/PublicMenuPage";
import LegacyRestaurantOrderRedirect from "@/pages/LegacyRestaurantOrderRedirect";

import ReportsPage from "@/pages/ReportsPage";
import PlatformLoginPage from "@/pages/platform/PlatformLoginPage";
import PlatformLayout from "@/layouts/PlatformLayout";
import PlatformProtectedRoute from "@/routes/PlatformProtectedRoute";
import PlatformDashboardPage from "@/pages/platform/PlatformDashboardPage";
import PlatformTenantsPage from "@/pages/platform/PlatformTenantsPage";
import PlatformTenantDetailPage from "@/pages/platform/PlatformTenantDetailPage";
import PlatformUsersPage from "@/pages/platform/PlatformUsersPage";
import PlatformPlansPage from "@/pages/platform/PlatformPlansPage";
import PlatformBillingPage from "@/pages/platform/PlatformBillingPage";
import PlatformSupportPage from "@/pages/platform/PlatformSupportPage";
import PlatformAuditPage from "@/pages/platform/PlatformAuditPage";

export default function AppRoutes() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/onboarding" element={<OnboardingPage />} />
        <Route path="/menu/:orgId/:tableSlug" element={<PublicMenuPage />} />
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
            <Route path="settings" element={<SettingsPage />} />
            <Route path="reports" element={<ReportsPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
