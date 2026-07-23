import { Alert, Box, Button, Card, CardContent, Stack, ToggleButton, ToggleButtonGroup, Typography } from "@mui/material";
import { Link as RouterLink } from "react-router-dom";
import TrendingUpOutlinedIcon from "@mui/icons-material/TrendingUpOutlined";
import GroupOutlinedIcon from "@mui/icons-material/GroupOutlined";
import AccountBalanceOutlinedIcon from "@mui/icons-material/AccountBalanceOutlined";
import AdminPanelSettingsOutlinedIcon from "@mui/icons-material/AdminPanelSettingsOutlined";
import PageHeader from "@/components/PageHeader";
import { KpiGrid } from "@/components/KpiCard";
import DataTable from "@/components/DataTable";
import SparklineBars from "@/components/SparklineBars";
import { formatMoney } from "@/utils/format";
import { useActivity, useDashboardSeries, useDashboardSummary, useInventorySummary, useLowStock, useTopProducts } from "@/services/dashboard";
import { useAuthStore } from "@/store/authStore";
import { useState } from "react";

/** Mirrors Flet build_dashboard KPI view modes (not a redesign). */
type TopView = "speedometer" | "modern" | "classic";

export default function DashboardPage() {
  const [topView, setTopView] = useState<TopView>("speedometer");
  const { canAccess, profile } = useAuthStore();
  const currency = profile?.currency || "USD";
  const summaryQ = useDashboardSummary();
  const lowStockQ = useLowStock();
  const activityQ = useActivity();
  const seriesQ = useDashboardSeries();
  const invSummaryQ = useInventorySummary();
  const topProductsQ = useTopProducts();

  const summaryRaw = summaryQ.data as Record<string, unknown> | undefined;
  const s = summaryRaw as Record<string, number> | undefined;
  const predictor = (summaryRaw?.required_profit_predictor ?? null) as Record<string, unknown> | null;
  const series = seriesQ.data as { labels?: string[]; revenue?: number[]; expenses?: number[] } | undefined;
  const inv = invSummaryQ.data as Record<string, number> | undefined;
  const activityRaw = activityQ.data as { sales?: Record<string, unknown>[]; expenses?: Record<string, unknown>[] } | undefined;

  const activityRows = [
    ...(activityRaw?.sales ?? []).map((row, i) => ({
      ...row,
      id: `sale-${i}`,
      type: "Sale",
      label: String(row.product_name ?? ""),
      amount: (row as { total_revenue?: number }).total_revenue,
    })),
    ...(activityRaw?.expenses ?? []).map((row, i) => ({
      ...row,
      id: `expense-${i}`,
      type: "Expense",
      label: String(row.title ?? ""),
      amount: (row as { amount?: number }).amount,
    })),
  ].slice(0, 10);

  const money = (n: number) => formatMoney(n, currency);

  // Flet: top metrics always Net margin, Avg order, Stock health, Sales count, Expenses count
  // Finance snapshot (Revenue/Expenses/Net/Margin) sits below regardless of view mode.
  const topKpis = [
    {
      label: "Net margin",
      value: `${Number(s?.margin ?? 0).toFixed(1)}%`,
      hint: "Net after expenses / revenue",
      color: "primary.main",
    },
    {
      label: "Avg order",
      value: money(s?.avg_order ?? 0),
      hint: "Average sale value",
      color: "text.primary",
    },
    {
      label: "Stock health",
      value: `${Number(inv?.good_skus ?? Math.max(0, (inv?.total_products ?? 0) - (inv?.low_stock_count ?? inv?.low_stock ?? 0)))} / ${inv?.total_products ?? 0}`,
      hint: "Good SKUs / total products",
      color: "success.main",
    },
    {
      label: "Sales count",
      value: String(s?.sales_count ?? 0),
      hint: "Sale records",
      color: "info.main",
    },
    {
      label: "Expenses count",
      value: String(s?.expense_count ?? 0),
      hint: "Expense entries",
      color: "warning.main",
    },
  ];

  const financeKpis = [
    {
      label: "Revenue",
      value: money(s?.revenue ?? 0),
      hint: `${s?.sales_count ?? 0} sale records`,
      color: "success.main",
    },
    {
      label: "Expenses",
      value: money(s?.expenses ?? 0),
      hint: `${s?.expense_count ?? 0} expense entries`,
      color: "error.main",
    },
    {
      label: "Net after expenses",
      value: money(s?.net ?? 0),
      hint: "Gross profit − expenses",
      color: (s?.net ?? 0) >= 0 ? "info.main" : "error.main",
    },
    {
      label: "Net margin",
      value: `${Number(s?.margin ?? 0).toFixed(1)}%`,
      hint: "Net after expenses / revenue",
      color: "primary.main",
    },
  ];

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="Performance, cash movement, and inventory at a glance."
        actions={
          <ToggleButtonGroup
            size="small"
            value={topView}
            exclusive
            onChange={(_, v) => v && setTopView(v)}
          >
            <ToggleButton value="speedometer">Speedometer</ToggleButton>
            <ToggleButton value="modern">Modern</ToggleButton>
            <ToggleButton value="classic">Classic</ToggleButton>
          </ToggleButtonGroup>
        }
      />

      {summaryQ.isError && (
        <Alert severity="error" sx={{ mb: 2 }}>
          Sign in and complete workspace onboarding to view dashboard metrics.
        </Alert>
      )}

      <KpiGrid items={topKpis} />
      <Typography variant="subtitle2" color="text.secondary" sx={{ mt: 1, mb: 0.5 }}>
        Finance snapshot
      </Typography>
      <KpiGrid items={financeKpis} />

      {predictor && (
        <Card sx={{ mb: 1.5 }}>
          <CardContent>
            <Typography variant="h6" gutterBottom>
              Required profit predictor
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
              Month {String(predictor.month ?? "")} — payroll + month-to-date expenses coverage.
            </Typography>
            <KpiGrid
              items={[
                { label: "Required profit", value: money(Number(predictor.required_profit ?? 0)) },
                { label: "Payroll required", value: money(Number(predictor.payroll_required ?? 0)) },
                { label: "MTD expenses", value: money(Number(predictor.monthly_required_expenses ?? 0)) },
                {
                  label: "Predicted revenue needed",
                  value: predictor.predicted_required_revenue != null
                    ? money(Number(predictor.predicted_required_revenue))
                    : "—",
                },
              ]}
            />
          </CardContent>
        </Card>
      )}

      <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", lg: "2fr 1fr" }, gap: 1.5, mb: 1.5 }}>
        <Card>
          <CardContent>
            <Typography variant="h6" gutterBottom>
              14-day revenue vs expenses
            </Typography>
            {series?.labels && (
              <SparklineBars
                labels={series.labels}
                revenue={series.revenue ?? []}
                expenses={series.expenses ?? []}
              />
            )}
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <Typography variant="h6" gutterBottom>
              Inventory snapshot
            </Typography>
            <Stack spacing={1}>
              <Typography variant="body2" color="text.secondary">
                Products: <strong>{inv?.total_products ?? 0}</strong>
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Low stock: <strong>{inv?.low_stock_count ?? inv?.low_stock ?? 0}</strong>
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Stock value: <strong>{money(inv?.stock_value ?? 0)}</strong>
              </Typography>
            </Stack>
          </CardContent>
        </Card>
      </Box>

      <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "1fr 1fr 1fr" }, gap: 1.5 }}>
        <Card>
          <CardContent>
            <Typography variant="h6" gutterBottom>
              Recent activity
            </Typography>
            <DataTable
              columns={[
                { id: "type", label: "Type" },
                { id: "label", label: "Description" },
                {
                  id: "amount",
                  label: "Amount",
                  align: "right",
                  render: (row) => money(Number((row as { amount?: number }).amount ?? 0)),
                },
              ]}
              rows={activityRows}
              loading={activityQ.isLoading}
              emptyMessage="No recent transactions"
              groupBy={{
                getKey: (r) => String((r as { type?: string }).type ?? "").toLowerCase() || "other",
              }}
            />
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <Typography variant="h6" gutterBottom>
              Low stock
            </Typography>
            <DataTable
              columns={[
                { id: "name", label: "Product" },
                { id: "stock", label: "Stock", align: "right" },
                { id: "min_stock", label: "Min", align: "right" },
              ]}
              rows={(lowStockQ.data as { id: number; name: string; stock: number; min_stock: number }[]) ?? []}
              loading={lowStockQ.isLoading}
              error={lowStockQ.isError ? "Unable to load low stock" : null}
              emptyMessage="All products are above minimum stock"
            />
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <Typography variant="h6" gutterBottom>
              Top products
            </Typography>
            <DataTable
              columns={[
                { id: "name", label: "Product" },
                { id: "stock", label: "Stock", align: "right" },
                {
                  id: "price",
                  label: "Price",
                  align: "right",
                  render: (row) => money(Number((row as { price?: number }).price ?? 0)),
                },
              ]}
              rows={(topProductsQ.data?.items ?? []) as unknown as Record<string, unknown>[]}
              loading={topProductsQ.isLoading}
              emptyMessage="No products yet"
            />
            <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>Business Pulse / Quick links</Typography>
            <Stack spacing={1} alignItems="flex-start">
              {canAccess("crm") && (
                <Button
                  component={RouterLink}
                  to="/app/crm"
                  variant="outlined"
                  size="small"
                  startIcon={<TrendingUpOutlinedIcon />}
                >
                  CRM — Pipeline
                </Button>
              )}
              {canAccess("crm") && (
                <Button
                  component={RouterLink}
                  to="/app/crm"
                  variant="outlined"
                  size="small"
                  startIcon={<GroupOutlinedIcon />}
                >
                  CRM — Partners
                </Button>
              )}
              {canAccess("accounts") && (
                <Button
                  component={RouterLink}
                  to="/app/accounts"
                  variant="outlined"
                  size="small"
                  startIcon={<AccountBalanceOutlinedIcon />}
                >
                  Accounts
                </Button>
              )}
              {canAccess("manager") && (
                <Button
                  component={RouterLink}
                  to="/app/manager"
                  variant="outlined"
                  size="small"
                  startIcon={<AdminPanelSettingsOutlinedIcon />}
                >
                  Manager Ops
                </Button>
              )}
            </Stack>
          </CardContent>
        </Card>
      </Box>
    </div>
  );
}
