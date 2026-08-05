import { useMemo, useState } from "react";
import {
  Alert, Autocomplete, Box, Button, Chip, Divider, Stack, TextField,
  ToggleButton, ToggleButtonGroup, Typography,
} from "@mui/material";
import { Link as RouterLink } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable, { dayGroupKey } from "@/components/DataTable";
import { KpiGrid } from "@/components/KpiCard";
import { useWorkspacePack } from "@/hooks/useWorkspacePack";
import { createDiscountRequest, createSale, fetchSales, fetchSalesProducts, Sale } from "@/services/sales";
import { Product } from "@/services/inventory";
import { approveSettlement, fetchRestaurant } from "@/services/restaurant";
import { fetchServicesFlags } from "@/services/settings";
import { useAuthStore } from "@/store/authStore";
import { apiErrorMessage, formatDate, formatMoney } from "@/utils/format";
import { invalidateAfterRestaurantSettlement, invalidateAfterSale } from "@/utils/queryInvalidation";

type SaleCatalogType = "storable" | "service";

function saleProfit(r: Sale): number {
  if (r.profit != null) return Number(r.profit);
  const revenue = r.total_revenue ?? r.unit_price * r.quantity;
  const unitCost = Number((r as { unit_cost?: number }).unit_cost ?? 0);
  return revenue - unitCost * r.quantity;
}

/** Mirrors ui/main_views.py build_sales — inline Record a Sale + history (+ restaurant cashier desk). */
export default function SalesPage() {
  const qc = useQueryClient();
  const profile = useAuthStore((s) => s.profile);
  const role = String(useAuthStore((s) => s.role) || "").toLowerCase();
  const bt = String(profile?.business_type ?? "").trim().toLowerCase();
  const isRestaurant =
    ["restaurant / food", "restaurant", "food", "food service"].includes(bt)
    || bt.includes("restaurant")
    || bt.includes("food");
  const canCashierDesk = isRestaurant && ["restaurant_cashier", "admin", "manager"].includes(role);

  const { inventoryMode, workflow } = useWorkspacePack();
  const servicesFlagsQ = useQuery({
    queryKey: ["settings", "services"],
    queryFn: fetchServicesFlags,
    staleTime: 60_000,
  });
  const catalogEnabled = Boolean(servicesFlagsQ.data?.catalog);
  const serviceOnly = inventoryMode === "none";
  const preferService = serviceOnly || Boolean((workflow as { prefer_service_products?: boolean })?.prefer_service_products);
  // Service-only / inventory_mode=none: sell services only. Mixed catalogs: show Inventory | Service.
  const showSaleTypeToggle = catalogEnabled && !serviceOnly;

  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [saleTypePick, setSaleTypePick] = useState<SaleCatalogType | null>(null);
  const [productId, setProductId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [unitPrice, setUnitPrice] = useState("");
  const [discPrice, setDiscPrice] = useState("");
  const [showDiscount, setShowDiscount] = useState(false);
  const [ticketFilter, setTicketFilter] = useState<"pending" | "approved" | "all">("pending");
  const [saleMsg, setSaleMsg] = useState<{ type: "success" | "error" | "info"; text: string } | null>(null);
  const [formErr, setFormErr] = useState("");

  const saleType: SaleCatalogType = !catalogEnabled
    ? "storable"
    : serviceOnly
      ? "service"
      : (saleTypePick ?? (preferService ? "service" : "storable"));
  const sellingService = saleType === "service";
  // Always "Service(s)" in Sales — users sell the services they offer (not industry nicknames).
  const serviceLabel = "Service";
  const servicePlural = "Services";

  const { data, isLoading, error } = useQuery({
    queryKey: ["sales", page + 1, pageSize],
    queryFn: () => fetchSales(page + 1, pageSize),
  });

  const restaurantQ = useQuery({
    queryKey: ["restaurant", "sales-cashier"],
    queryFn: fetchRestaurant,
    enabled: canCashierDesk,
  });

  const productsQ = useQuery({
    queryKey: ["sales", "products", "sales-form", saleType],
    queryFn: () => fetchSalesProducts(1, 200, "", saleType),
    enabled: !isRestaurant,
  });

  const products = (productsQ.data?.items ?? []) as Product[];
  const selected = useMemo(
    () => products.find((p) => String(p.id) === productId),
    [products, productId],
  );

  const stockHint = selected
    ? sellingService
      ? `${serviceLabel} (no stock)  ·  List price: ${formatMoney(selected.price)}`
      : `In stock: ${selected.stock}  ·  List price: ${formatMoney(selected.price)}${
          selected.is_low_stock || (selected.min_stock != null && selected.stock <= selected.min_stock)
            ? "  (low stock)"
            : ""
        }`
    : "";

  const resetPickedItem = () => {
    setProductId("");
    setUnitPrice("");
    setDiscPrice("");
    setFormErr("");
  };

  const onSaleTypeChange = (_: React.MouseEvent<HTMLElement>, next: SaleCatalogType | null) => {
    if (!next || next === saleType) return;
    setSaleTypePick(next);
    resetPickedItem();
  };

  const onPickProduct = (id: string) => {
    setProductId(id);
    const p = products.find((x) => String(x.id) === id);
    if (p) setUnitPrice(String(p.price ?? ""));
  };

  const createMut = useMutation({
    mutationFn: () => {
      if (!productId) throw new Error(sellingService ? `Select a ${serviceLabel.toLowerCase()}.` : "Select a product.");
      const qty = Number(quantity);
      if (!(qty > 0)) throw new Error("Quantity must be greater than 0.");
      return createSale(Number(productId), qty, unitPrice ? Number(unitPrice) : undefined);
    },
    onSuccess: (res) => {
      invalidateAfterSale(qc);
      setProductId("");
      setQuantity("1");
      setUnitPrice("");
      setFormErr("");
      const isDiscountReq = !!res && typeof res === "object"
        && "requested_price" in (res as object)
        && !("total_revenue" in (res as object));
      setSaleMsg(isDiscountReq
        ? { type: "info", text: "Discount request submitted for approval. Stock was not changed." }
        : {
          type: "success",
          text: sellingService ? `${serviceLabel} sale recorded.` : "Inventory sale recorded.",
        });
    },
    onError: (err) => {
      setFormErr(apiErrorMessage(err));
      setSaleMsg({ type: "error", text: apiErrorMessage(err) });
    },
  });

  const discMut = useMutation({
    mutationFn: () => {
      if (!productId) throw new Error("Select a product.");
      if (!discPrice) throw new Error("Requested price is required.");
      return createDiscountRequest({
        product_id: Number(productId),
        quantity: Number(quantity),
        requested_price: Number(discPrice),
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sales"] });
      qc.invalidateQueries({ queryKey: ["manager"] });
      qc.invalidateQueries({ queryKey: ["users", "discounts"] });
      setDiscPrice("");
      setShowDiscount(false);
      setSaleMsg({ type: "info", text: "Discount request submitted for approval." });
    },
    onError: (err) => setSaleMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const approveMut = useMutation({
    mutationFn: approveSettlement,
    onSuccess: (res) => {
      invalidateAfterRestaurantSettlement(qc);
      const posted = Number((res as { posted_sales?: number })?.posted_sales ?? 0);
      const skipped = Number((res as { skipped_unlinked?: number })?.skipped_unlinked ?? 0);
      setSaleMsg({
        type: "success",
        text: `Settlement approved. Sales posted: ${posted}${skipped ? `, skipped: ${skipped} (missing inventory link).` : "."}`,
      });
    },
    onError: (err) => setSaleMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const settlements = ((restaurantQ.data as { settlement_tickets?: Record<string, unknown>[] })?.settlement_tickets) ?? [];
  const pending = settlements.filter((s) => (s as { status?: string }).status === "pending");
  const approved = settlements.filter((s) => (s as { status?: string }).status === "approved");
  const filteredTickets =
    ticketFilter === "pending" ? pending
      : ticketFilter === "approved" ? approved
        : settlements;
  const pendingTotal = pending.reduce((sum, s) => sum + Number((s as { total?: number }).total ?? 0), 0);

  return (
    <div>
      <PageHeader title="Sales" />

      {saleMsg && (
        <Alert severity={saleMsg.type} sx={{ mb: 2 }} onClose={() => setSaleMsg(null)}>{saleMsg.text}</Alert>
      )}

      {!isRestaurant && (
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap sx={{ mb: 2 }}>
          <Button component={RouterLink} to="/app/crm" size="small" variant="outlined">CRM — Pipeline</Button>
          <Button component={RouterLink} to="/app/crm" size="small" variant="outlined">CRM — Activities</Button>
          <Button component={RouterLink} to="/app/accounts" size="small" variant="outlined">Accounts — Reports</Button>
        </Stack>
      )}

      {canCashierDesk && (
        <>
          <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 0.5 }}>Restaurant Cashier Desk</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
            Approve paid tickets here to post sales, settle invoices, and close table tabs.
          </Typography>
          <KpiGrid
            items={[
              { label: "Pending tickets", value: String(pending.length) },
              { label: "Pending total", value: formatMoney(pendingTotal) },
              { label: "Approved tickets", value: String(approved.length) },
            ]}
          />
          <Typography variant="subtitle2" fontWeight={700} sx={{ mt: 2, mb: 0.5 }}>Pending Payment Tickets</Typography>
          <Stack direction="row" spacing={1} sx={{ mb: 1.5 }}>
            {(["pending", "approved", "all"] as const).map((f) => (
              <Button key={f} size="small" variant={ticketFilter === f ? "contained" : "outlined"} onClick={() => setTicketFilter(f)}>
                {f === "pending" ? "Pending" : f === "approved" ? "Approved" : "All"}
              </Button>
            ))}
          </Stack>
          <DataTable
            columns={[
              { id: "table_name", label: "Table" },
              { id: "total", label: "Total", align: "right", render: (r) => formatMoney(Number((r as { total?: number }).total ?? 0)) },
              { id: "payment_method", label: "Method" },
              { id: "status", label: "Status" },
              {
                id: "actions",
                label: "",
                render: (r) => (r as { status?: string }).status === "pending" ? (
                  <Button size="small" variant="contained" disabled={approveMut.isPending} onClick={() => approveMut.mutate(String((r as { id: string }).id))}>
                    Approve
                  </Button>
                ) : null,
              },
            ]}
            rows={filteredTickets}
            loading={restaurantQ.isLoading}
            emptyMessage="No payment tickets"
          />
          <Divider sx={{ my: 2 }} />
          <Typography variant="subtitle1" fontWeight={600} sx={{ mb: 1.5 }}>Sales History (Restaurant)</Typography>
        </>
      )}

      {!isRestaurant && (
        <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 3 }}>
          <Typography fontWeight={700} sx={{ mb: 1 }}>Record a Sale</Typography>
          <Stack spacing={1.5}>
            {showSaleTypeToggle ? (
              <Box>
                <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 0.75 }}>
                  What are you selling?
                </Typography>
                <ToggleButtonGroup
                  exclusive
                  size="small"
                  color="primary"
                  value={saleType}
                  onChange={onSaleTypeChange}
                >
                  <ToggleButton value="storable">Inventory</ToggleButton>
                  <ToggleButton value="service">{serviceLabel}</ToggleButton>
                </ToggleButtonGroup>
              </Box>
            ) : (
              <Typography variant="body2" color="text.secondary">
                {serviceOnly
                  ? `Service-only workspace — selling from ${servicePlural}.`
                  : catalogEnabled
                    ? `Selling ${sellingService ? servicePlural.toLowerCase() : "inventory"}.`
                    : "Selling inventory products."}
              </Typography>
            )}
            <Autocomplete
              key={saleType}
              options={products}
              loading={productsQ.isLoading}
              getOptionLabel={(p) => `${p.name} — ${formatMoney(p.price)}`}
              filterOptions={(opts, { inputValue }) => {
                const q = inputValue.trim().toLowerCase();
                if (!q) return opts;
                return opts.filter((p) => p.name.toLowerCase().includes(q));
              }}
              value={selected ?? null}
              onChange={(_e, value) => onPickProduct(value ? String(value.id) : "")}
              isOptionEqualToValue={(a, b) => a.id === b.id}
              renderInput={(params) => (
                <TextField
                  {...params}
                  label={sellingService ? serviceLabel : "Inventory product"}
                  required
                  fullWidth
                  helperText={
                    sellingService
                      ? `Choose from ${servicePlural}`
                      : "Choose from Inventory (stocked items)"
                  }
                />
              )}
            />
            {stockHint && <Typography variant="caption" color="text.secondary">{stockHint}</Typography>}
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <TextField label="Quantity" type="number" value={quantity} onChange={(e) => setQuantity(e.target.value)} sx={{ width: 140 }} />
              <TextField label="Unit price" type="number" value={unitPrice} onChange={(e) => setUnitPrice(e.target.value)} sx={{ width: 160 }} helperText="Leave at list price, or lower to request a discount" />
            </Stack>
            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="center">
              <Button
                variant="contained"
                color="success"
                onClick={() => createMut.mutate()}
                disabled={!productId || createMut.isPending}
              >
                {sellingService ? `Record ${serviceLabel} Sale` : "Record Inventory Sale"}
              </Button>
              <Button size="small" variant="text" onClick={() => setShowDiscount((v) => !v)}>
                {showDiscount ? "Hide discount request" : "Request discount"}
              </Button>
            </Stack>
            {formErr && <Alert severity="error" onClose={() => setFormErr("")}>{formErr}</Alert>}
            {showDiscount && (
              <Box sx={{ p: 1.5, bgcolor: "action.hover", borderRadius: 1 }}>
                <Typography variant="subtitle2" sx={{ mb: 1 }}>Request discount</Typography>
                <Stack direction={{ xs: "column", sm: "row" }} spacing={1} alignItems="flex-start">
                  <TextField label="Requested price" type="number" value={discPrice} onChange={(e) => setDiscPrice(e.target.value)} size="small" sx={{ width: 160 }} />
                  <Button variant="outlined" onClick={() => discMut.mutate()} disabled={!productId || !discPrice || discMut.isPending}>
                    Submit request
                  </Button>
                </Stack>
              </Box>
            )}
          </Stack>
        </Box>
      )}

      {!isRestaurant && (
        <>
          <Divider sx={{ mb: 2 }} />
          <Typography variant="subtitle1" fontWeight={600} sx={{ mb: 1.5 }}>Sales History</Typography>
        </>
      )}

      <DataTable<Sale>
        columns={[
          { id: "product_name", label: "Product" },
          {
            id: "product_type",
            label: "Type",
            render: (r) => (
              <Chip
                size="small"
                label={r.product_type === "service" ? "Service" : "Inventory"}
                color={r.product_type === "service" ? "info" : "default"}
                variant="outlined"
              />
            ),
          },
          { id: "quantity", label: "Qty", align: "right" },
          { id: "unit_price", label: "Unit price", align: "right", render: (r) => formatMoney(r.unit_price) },
          {
            id: "revenue",
            label: "Revenue",
            align: "right",
            render: (r) => formatMoney(r.total_revenue ?? r.unit_price * r.quantity),
          },
          { id: "profit", label: "Profit", align: "right", render: (r) => formatMoney(saleProfit(r)) },
          { id: "created_at", label: "Date", render: (r) => formatDate(r.created_at) },
        ]}
        rows={data?.items ?? []}
        loading={isLoading}
        error={error ? apiErrorMessage(error) : null}
        page={page}
        pageSize={pageSize}
        total={data?.total ?? 0}
        onPageChange={setPage}
        onPageSizeChange={(s) => { setPageSize(s); setPage(0); }}
        emptyMessage="No sales recorded yet"
        groupBy={{
          getKey: (r) => dayGroupKey(r.created_at),
          getLabel: (k, rows) => (k === "unknown" ? "Unknown date" : formatDate(rows[0]?.created_at ?? k)),
          sortKeys: (a, b) => b.localeCompare(a),
        }}
      />
    </div>
  );
}
