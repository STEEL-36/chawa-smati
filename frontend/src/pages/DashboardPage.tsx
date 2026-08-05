import { Alert, Box, Button, Card, CardContent, Chip, Stack, TextField, ToggleButton, ToggleButtonGroup, Typography } from "@mui/material";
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
import {
  FinancialInterval,
  FinancialReportRow,
  useActivity,
  useDashboardSeries,
  useDashboardSummary,
  useFinancialReport,
  useInventorySummary,
  useLowStock,
  useTopProducts,
} from "@/services/dashboard";
import { useAuthStore } from "@/store/authStore";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchServicesFlags, fetchWorkspaceConfig } from "@/services/settings";
import { fetchWorkflowBoard } from "@/services/jobCards";

/** Mirrors Flet build_dashboard KPI view modes (not a redesign). */
type TopView = "speedometer" | "modern" | "classic";

const todayIso = () => new Date().toISOString().slice(0, 10);

export default function DashboardPage() {
  const [topView, setTopView] = useState<TopView>("speedometer");
  const [finInterval, setFinInterval] = useState<FinancialInterval>("day");
  const [selectedDay, setSelectedDay] = useState(todayIso);
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [finLine, setFinLine] = useState<"inventory" | "service" | "combined">("combined");
  const { canAccess, profile } = useAuthStore();
  const currency = profile?.currency || "USD";
  const summaryQ = useDashboardSummary();
  const lowStockQ = useLowStock();
  const activityQ = useActivity();
  const seriesQ = useDashboardSeries();
  const invSummaryQ = useInventorySummary();
  const topProductsQ = useTopProducts();
  const workspaceQ = useQuery({
    queryKey: ["settings", "workspace"],
    queryFn: fetchWorkspaceConfig,
    staleTime: 60_000,
  });
  const workspaceMode = String(workspaceQ.data?.mode || "retail").toLowerCase();
  const isHybrid = workspaceMode === "hybrid";
  const finReportQ = useFinancialReport({
    interval: finInterval,
    start:
      finInterval === "custom"
        ? customStart
        : finInterval === "day"
          ? selectedDay
          : undefined,
    end:
      finInterval === "custom"
        ? customEnd
        : finInterval === "day"
          ? selectedDay
          : undefined,
    business_line: isHybrid ? finLine : "combined",
  });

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

  const finRows = useMemo(
    () => (finReportQ.data?.rows ?? []).map((r, i) => ({ ...r, id: r.period_start || String(i) })),
    [finReportQ.data?.rows],
  );
  const finTotals = finReportQ.data?.totals;
  const finRangeLabel = finReportQ.data
    ? finReportQ.data.start === finReportQ.data.end
      ? finReportQ.data.start
      : `${finReportQ.data.start} → ${finReportQ.data.end}`
    : "";
  const finTotalPrefix = finInterval === "day" ? "Day" : "Total";

  const intervalLabel: Record<FinancialInterval, string> = {
    day: "Daily",
    week: "Weekly",
    month: "Monthly",
    year: "Annually",
    custom: "Custom",
  };

  const servicesFlagsQ = useQuery({
    queryKey: ["settings", "services"],
    queryFn: fetchServicesFlags,
    staleTime: 60_000,
  });
  const processEnabled = Boolean(workspaceQ.data?.process?.enabled);
  const jobCardsOn = Boolean(servicesFlagsQ.data?.job_cards);
  const boardQ = useQuery({
    queryKey: ["services", "workflow-board"],
    queryFn: fetchWorkflowBoard,
    enabled: processEnabled && jobCardsOn && workspaceQ.data?.process?.entity === "job_card",
    staleTime: 30_000,
  });
  const inventoryMode = String(workspaceQ.data?.inventory_mode || "sales");
  const dashPack = workspaceQ.data?.dashboard || {};
  const processLabel = String(workspaceQ.data?.process?.label || "");
  const reportHints = (workspaceQ.data?.process?.reports as { suggested?: string[] } | undefined)?.suggested
    || workspaceQ.data?.reports?.emphasis
    || [];
  const hideWidgetList = (dashPack.hide_widgets || []).map(String);
  const dashEmphasis = String(dashPack.emphasis || "retail");
  const totalProducts = Number(inv?.total_products ?? 0);
  const goodSkus = Number(
    inv?.good_skus ?? Math.max(0, totalProducts - Number(inv?.low_stock_count ?? inv?.low_stock ?? 0)),
  );
  const stockHealthPct = totalProducts > 0 ? (goodSkus / totalProducts) * 100 : 0;

  // Soft adaptation: pack hide_widgets + service / no-inventory prioritize revenue over stock.
  const topKpis = useMemo(() => {
    const hide = new Set(hideWidgetList);
    const stock = {
      label: inventoryMode === "internal" ? "Parts health" : "Stock health",
      value: `${stockHealthPct.toFixed(1)}%`,
      hint: inventoryMode === "internal"
        ? `${goodSkus} / ${totalProducts} parts in good stock`
        : `${goodSkus} / ${totalProducts} good SKUs`,
      color: "success.main",
      _key: "stock",
    };
    const items: Array<{
      label: string; value: string; hint: string; color: string; _key: string;
    }> = [
      {
        label: "Net margin",
        value: `${Number(s?.margin ?? 0).toFixed(1)}%`,
        hint: "Net after expenses / revenue",
        color: "primary.main",
        _key: "margin",
      },
      {
        label: "Avg order",
        value: formatMoney(s?.avg_order ?? 0, currency),
        hint: "Average sale value",
        color: "text.primary",
        _key: "avg_order",
      },
      {
        label: "Sales count",
        value: String(s?.sales_count ?? 0),
        hint: "Sale records",
        color: "info.main",
        _key: "sales_count",
      },
      {
        label: "Expenses count",
        value: String(s?.expense_count ?? 0),
        hint: "Expense entries",
        color: "warning.main",
        _key: "expenses_count",
      },
      stock,
    ];
    let ordered = items;
    const customPriority = (dashPack.priority || []).map(String);
    const useCustom = Boolean((dashPack as { custom_layout?: boolean }).custom_layout) && customPriority.length > 0;
    if (useCustom) {
      const byKey = Object.fromEntries(items.map((i) => [i._key, i]));
      ordered = customPriority.map((k) => byKey[k]).filter(Boolean) as typeof items;
      // append any remaining known widgets not in priority
      items.forEach((i) => {
        if (!customPriority.includes(i._key)) ordered.push(i);
      });
    } else if (inventoryMode === "none" || workspaceMode === "service" || dashEmphasis !== "retail") {
      ordered = [
        items.find((i) => i._key === "margin")!,
        items.find((i) => i._key === "avg_order")!,
        items.find((i) => i._key === "sales_count")!,
        items.find((i) => i._key === "expenses_count")!,
        items.find((i) => i._key === "stock")!,
      ];
    } else {
      ordered = [
        items.find((i) => i._key === "margin")!,
        items.find((i) => i._key === "avg_order")!,
        items.find((i) => i._key === "stock")!,
        items.find((i) => i._key === "sales_count")!,
        items.find((i) => i._key === "expenses_count")!,
      ];
    }
    return ordered
      .filter((i) => !hide.has(i._key))
      .map(({ _key, ...rest }) => rest);
  }, [s, currency, workspaceMode, inventoryMode, hideWidgetList.join(","), dashEmphasis, JSON.stringify(dashPack.priority || []), (dashPack as { custom_layout?: boolean }).custom_layout, stockHealthPct, goodSkus, totalProducts]);

  const byLineRaw = (summaryRaw?.by_line ?? null) as Record<string, unknown> | null;
  const lineBlock = (key: "inventory" | "service" | "combined") =>
    (byLineRaw?.[key] ?? null) as Record<string, number> | null;
  const sharedExpenses = Number(byLineRaw?.shared_expenses ?? 0);
  const lineFinanceKpis = (line: "inventory" | "service" | "combined", title: string) => {
    const b = lineBlock(line);
    return {
      title,
      items: [
        {
          label: "Revenue",
          value: money(b?.revenue ?? (line === "combined" ? s?.revenue ?? 0 : 0)),
          hint: `${b?.sales_count ?? (line === "combined" ? s?.sales_count ?? 0 : 0)} sale records`,
          color: "success.main",
        },
        {
          label: "Expenses",
          value: money(b?.expenses ?? (line === "combined" ? s?.expenses ?? 0 : 0)),
          hint: line === "combined"
            ? `${b?.expense_count ?? s?.expense_count ?? 0} expense entries (includes Both)`
            : `${b?.expense_count ?? 0} tagged to ${title.toLowerCase()}`,
          color: "error.main",
        },
        {
          label: "Net after expenses",
          value: money(b?.net ?? (line === "combined" ? s?.net ?? 0 : 0)),
          hint: "Gross profit − expenses",
          color: (b?.net ?? (line === "combined" ? s?.net ?? 0 : 0)) >= 0 ? "info.main" : "error.main",
        },
        {
          label: "Net margin",
          value: `${Number(b?.margin ?? (line === "combined" ? s?.margin ?? 0 : 0)).toFixed(1)}%`,
          hint: "Net after expenses / revenue",
          color: "primary.main",
        },
      ],
    };
  };

  const financeLineLabels: Record<"inventory" | "service" | "combined", string> = {
    inventory: "Inventory",
    service: "Service",
    combined: "Combined",
  };
  const financeKpis = lineFinanceKpis(
    isHybrid ? finLine : "combined",
    financeLineLabels[isHybrid ? finLine : "combined"],
  ).items;

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle={
          processEnabled && processLabel
            ? `${processLabel} — workflow status, KPIs, and finance.`
            : "Performance, cash movement, and inventory at a glance."
        }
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

      {boardQ.data?.enabled && (
        <Box sx={{ mb: 2 }}>
          <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 0.75 }}>
            {boardQ.data.process_label || "Workflow"} status
          </Typography>
          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
            {(boardQ.data.stages || []).map((st) => (
              <Chip
                key={st.id}
                size="small"
                variant="outlined"
                label={`${st.label}: ${boardQ.data?.counts?.[st.id] ?? 0}`}
              />
            ))}
            <Chip
              size="small"
              color="primary"
              label={`Open jobs: ${boardQ.data.open_jobs ?? 0}`}
            />
          </Stack>
          {reportHints.length > 0 && (
            <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.75 }}>
              Suggested reports: {reportHints.map((h) => String(h).replace(/_/g, " ")).join(" · ")}
            </Typography>
          )}
        </Box>
      )}

      <KpiGrid items={topKpis} />
      <Stack
        direction={{ xs: "column", sm: "row" }}
        justifyContent="space-between"
        alignItems={{ xs: "flex-start", sm: "center" }}
        spacing={1}
        sx={{ mt: 1, mb: 0.5 }}
      >
        <Typography variant="subtitle2" color="text.secondary">
          Finance snapshot{isHybrid ? ` — ${financeLineLabels[finLine]}` : ""}
        </Typography>
        {isHybrid && (
          <ToggleButtonGroup
            size="small"
            exclusive
            color="primary"
            value={finLine}
            onChange={(_, v) => v && setFinLine(v)}
          >
            <ToggleButton value="inventory" sx={{ textTransform: "none" }}>Inventory</ToggleButton>
            <ToggleButton value="service" sx={{ textTransform: "none" }}>Service</ToggleButton>
            <ToggleButton value="combined" sx={{ textTransform: "none" }}>Combined</ToggleButton>
          </ToggleButtonGroup>
        )}
      </Stack>
      <KpiGrid items={financeKpis} />
      {isHybrid && finLine === "combined" && sharedExpenses > 0 && (
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 1 }}>
          Shared (“Both”) expenses {money(sharedExpenses)} are included in Combined.
        </Typography>
      )}

      <Card sx={{ mb: 1.5 }}>
        <CardContent>
          <Stack
            direction={{ xs: "column", sm: "row" }}
            justifyContent="space-between"
            alignItems={{ xs: "flex-start", sm: "center" }}
            spacing={1.5}
            sx={{ mb: 1.5 }}
          >
            <Box>
              <Typography variant="h6" gutterBottom sx={{ mb: 0.25 }}>
                Revenue & expenses by period
              </Typography>
              <Typography variant="body2" color="text.secondary">
                {finInterval === "day"
                  ? finRangeLabel
                    ? `Figures for ${finRangeLabel} only (not all-time).`
                    : "Pick a date to see that day's revenue, profit, expenses, and net."
                  : finRangeLabel || "Revenue, gross profit, expenses, and net for each period."}
              </Typography>
            </Box>
            <ToggleButtonGroup
              size="small"
              value={finInterval}
              exclusive
              onChange={(_, v) => v && setFinInterval(v)}
              sx={{ flexWrap: "wrap" }}
            >
              {(["day", "week", "month", "year", "custom"] as FinancialInterval[]).map((k) => (
                <ToggleButton key={k} value={k} sx={{ textTransform: "none" }}>
                  {intervalLabel[k]}
                </ToggleButton>
              ))}
            </ToggleButtonGroup>
          </Stack>

          {isHybrid && (
            <Stack direction="row" spacing={1} sx={{ mb: 1.5 }} alignItems="center" flexWrap="wrap" useFlexGap>
              <Typography variant="caption" color="text.secondary">Business line</Typography>
              <ToggleButtonGroup
                size="small"
                exclusive
                value={finLine}
                onChange={(_, v) => v && setFinLine(v)}
              >
                <ToggleButton value="inventory" sx={{ textTransform: "none" }}>Inventory</ToggleButton>
                <ToggleButton value="service" sx={{ textTransform: "none" }}>Service</ToggleButton>
                <ToggleButton value="combined" sx={{ textTransform: "none" }}>Combined</ToggleButton>
              </ToggleButtonGroup>
            </Stack>
          )}

          {finInterval === "day" && (
            <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} sx={{ mb: 2 }}>
              <TextField
                label="Date"
                type="date"
                size="small"
                value={selectedDay}
                onChange={(e) => setSelectedDay(e.target.value)}
                InputLabelProps={{ shrink: true }}
                sx={{ width: { xs: "100%", sm: 180 } }}
              />
            </Stack>
          )}

          {finInterval === "custom" && (
            <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} sx={{ mb: 2 }}>
              <TextField
                label="From"
                type="date"
                size="small"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
                InputLabelProps={{ shrink: true }}
                sx={{ width: { xs: "100%", sm: 180 } }}
              />
              <TextField
                label="To"
                type="date"
                size="small"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
                InputLabelProps={{ shrink: true }}
                sx={{ width: { xs: "100%", sm: 180 } }}
              />
            </Stack>
          )}

          {finTotals && (
            <KpiGrid
              items={[
                { label: `${finTotalPrefix} revenue`, value: money(finTotals.revenue), color: "success.main" },
                { label: `${finTotalPrefix} profit`, value: money(finTotals.profit), color: "info.main" },
                { label: `${finTotalPrefix} expenses`, value: money(finTotals.expenses), color: "error.main" },
                { label: "Net", value: money(finTotals.net), color: finTotals.net >= 0 ? "primary.main" : "error.main" },
              ]}
            />
          )}

          {finReportQ.isError && (
            <Alert severity="error" sx={{ mt: 1.5 }}>
              Could not load financial report for this period.
            </Alert>
          )}

          <Box sx={{ mt: 1.5 }}>
            <DataTable<FinancialReportRow & { id: string }>
              columns={[
                { id: "period", label: finInterval === "day" ? "Date" : "Period" },
                {
                  id: "revenue",
                  label: "Revenue",
                  align: "right",
                  render: (r) => money(r.revenue),
                },
                {
                  id: "expenses",
                  label: "Expenses",
                  align: "right",
                  render: (r) => money(r.expenses),
                },
                {
                  id: "profit",
                  label: "Profit",
                  align: "right",
                  render: (r) => money(r.profit),
                },
                {
                  id: "net",
                  label: "Net",
                  align: "right",
                  render: (r) => money(r.net),
                },
                {
                  id: "margin",
                  label: "Margin",
                  align: "right",
                  render: (r) => `${Number(r.margin ?? 0).toFixed(1)}%`,
                },
              ]}
              rows={finRows}
              loading={finReportQ.isLoading}
              emptyMessage={
                finInterval === "custom" && (!customStart || !customEnd)
                  ? "Pick a start and end date for the custom range."
                  : "No financial activity in this period."
              }
            />
          </Box>
        </CardContent>
      </Card>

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
