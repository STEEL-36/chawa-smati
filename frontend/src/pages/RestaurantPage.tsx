import { useMemo, useState } from "react";
import {
  Alert, Box, Button, Card, CardContent, Dialog, DialogActions, DialogContent, DialogTitle,
  Grid, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import SectionTabs from "@/components/SectionTabs";
import DataTable from "@/components/DataTable";
import FileUpload from "@/components/FileUpload";
import { KpiGrid } from "@/components/KpiCard";
import {
  acceptOrder, addServedItem, addToDayMenu, approveSettlement, clearDayMenu, clearTableTickets,
  closeTable, completeOrderAndPostSale, createManualTicket, createSettlement, createTable, deleteServedItem,
  exportShiftCsv, fetchClosePreview, fetchReadyBoard, fetchRestaurant, fetchRestaurantMetrics,
  fetchRestaurantProducts, fetchShiftReport, getTableLinks, placeStaffOrder, postTicketSale, setTableStatus, syncTableInvoice, updateOrderStatus,
  updateServedItem, updateTableLayout, updateTicketStatus,
} from "@/services/restaurant";
import { useAuthStore } from "@/store/authStore";
import { restaurantCan } from "@/utils/restaurantPerms";
import { formatMoney } from "@/utils/format";
import { invalidateAfterRestaurantSettlement } from "@/utils/queryInvalidation";

const STATIONS = ["assembly", "grill", "fry", "bar", "dessert"];
const PAYMENT_METHODS = ["cash", "card", "mobile", "invoice"];

export default function RestaurantPage() {
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.role);
  const can = (p: string) => restaurantCan(role, p);

  const [tableOpen, setTableOpen] = useState(false);
  const [showItemForm, setShowItemForm] = useState(false);
  const [closeOpen, setCloseOpen] = useState(false);
  const [closeTableId, setCloseTableId] = useState("");
  const [closePreview, setClosePreview] = useState<Record<string, unknown> | null>(null);
  const [closePayment, setClosePayment] = useState("cash");
  const [closeBusy, setCloseBusy] = useState(false);
  const [editItem, setEditItem] = useState<Record<string, unknown> | null>(null);
  const [ticketOpen, setTicketOpen] = useState(false);
  const [tableForm, setTableForm] = useState({ name: "", seats: 4, zone: "" });
  const [itemForm, setItemForm] = useState({ name: "", price: 0, station: "assembly", image_url: "", inventory_product_id: "" });
  const [kitchenTableId, setKitchenTableId] = useState("");
  const [menuPick, setMenuPick] = useState("");
  const [linkMsg, setLinkMsg] = useState("");
  const [qrOpen, setQrOpen] = useState(false);
  const [qrInfo, setQrInfo] = useState<{ order_url: string; qr_url: string; name?: string } | null>(null);
  const [staffOrder, setStaffOrder] = useState({
    table_id: "", product_id: "", quantity: "1", note: "", channel: "dine-in", sla_minutes: "15",
  });
  const [floorZone, setFloorZone] = useState("all");
  const [kitchenStation, setKitchenStation] = useState("all");
  const [settleMethod, setSettleMethod] = useState("cash");
  const [actionMsg, setActionMsg] = useState<{ type: "success" | "error" | "info"; text: string } | null>(null);
  const [ticketForm, setTicketForm] = useState({
    product_name: "", quantity: 1, unit_price: 0, station: "assembly", table_id: "", note: "",
  });
  const [shiftForm, setShiftForm] = useState({ opening: 0, paid_out: 0, actual: 0, manager_note: "" });

  const storeQ = useQuery({ queryKey: ["restaurant"], queryFn: fetchRestaurant });
  const metricsQ = useQuery({ queryKey: ["restaurant", "metrics"], queryFn: fetchRestaurantMetrics });
  const readyQ = useQuery({ queryKey: ["restaurant", "ready"], queryFn: fetchReadyBoard });
  const shiftQ = useQuery({ queryKey: ["restaurant", "shift"], queryFn: fetchShiftReport });
  const invProductsQ = useQuery({
    queryKey: ["restaurant", "products", "restaurant-link"],
    queryFn: () => fetchRestaurantProducts(1, 200),
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["restaurant"] });

  const tableMut = useMutation({
    mutationFn: () => {
      if (!tableForm.name.trim()) throw new Error("Table name is required.");
      return createTable(tableForm);
    },
    onSuccess: () => {
      invalidate();
      setTableForm({ name: "", seats: 4, zone: "" });
      setActionMsg({ type: "success", text: "Table created." });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionMsg({ type: "error", text: String(detail || (err as Error).message || "Create table failed.") });
    },
  });
  const itemMut = useMutation({
    mutationFn: () => {
      if (!itemForm.name.trim()) throw new Error("Item name is required.");
      const payload = {
        ...itemForm,
        inventory_product_id: itemForm.inventory_product_id ? Number(itemForm.inventory_product_id) : null,
      };
      return editItem
        ? updateServedItem(Number(editItem.id), payload)
        : addServedItem(payload);
    },
    onSuccess: () => {
      invalidate();
      setEditItem(null);
      setItemForm({ name: "", price: 0, station: "assembly", image_url: "", inventory_product_id: "" });
      setShowItemForm(false);
      setActionMsg({ type: "success", text: editItem ? "Item updated." : "Menu item saved." });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionMsg({ type: "error", text: String(detail || (err as Error).message || "Save item failed.") });
    },
  });
  const delItemMut = useMutation({ mutationFn: (id: number) => deleteServedItem(id), onSuccess: invalidate });
  const menuMut = useMutation({ mutationFn: () => addToDayMenu(Number(menuPick)), onSuccess: invalidate });
  const clearMenuMut = useMutation({ mutationFn: clearDayMenu, onSuccess: invalidate });
  const acceptMut = useMutation({ mutationFn: acceptOrder, onSuccess: invalidate });
  const staffOrderMut = useMutation({
    mutationFn: () => placeStaffOrder({
      table_id: staffOrder.table_id,
      product_id: Number(staffOrder.product_id),
      quantity: Number(staffOrder.quantity || 1),
      note: staffOrder.note,
      channel: staffOrder.channel,
      sla_minutes: Number(staffOrder.sla_minutes || 15),
    }),
    onSuccess: () => {
      invalidate();
      setStaffOrder((s) => ({ ...s, quantity: "1", note: "" }));
      setActionMsg({ type: "success", text: "Client order placed. Waiter notified." });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionMsg({ type: "error", text: String(detail || "Place order failed.") });
    },
  });
  const orderMut = useMutation({ mutationFn: ({ id, status }: { id: string; status: string }) => updateOrderStatus(id, status), onSuccess: invalidate });
  const ticketMut = useMutation({ mutationFn: ({ id, status }: { id: string; status: string }) => updateTicketStatus(id, status), onSuccess: invalidate });
  const postSaleMut = useMutation({
    mutationFn: (ticketId: string) => postTicketSale(ticketId),
    onSuccess: (res) => {
      invalidateAfterRestaurantSettlement(qc);
      const msg = String((res as { message?: string })?.message || "");
      const posted = Boolean((res as { posted_to_sales?: boolean })?.posted_to_sales);
      setActionMsg({
        type: posted ? "success" : "info",
        text: msg || (posted ? "Posted to sales." : "Order completed (not posted to Sales — link inventory product)."),
      });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionMsg({ type: "error", text: String(detail || "Post sale failed.") });
    },
  });
  const completePostMut = useMutation({
    mutationFn: (orderId: string) => completeOrderAndPostSale(orderId),
    onSuccess: (res) => {
      invalidateAfterRestaurantSettlement(qc);
      const msg = String((res as { message?: string })?.message || "Order completed.");
      setActionMsg({ type: "success", text: msg });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionMsg({ type: "error", text: String(detail || "Complete & post sale failed.") });
    },
  });
  const manualTicketMut = useMutation({
    mutationFn: () => createManualTicket({
      ...ticketForm,
      table_id: ticketForm.table_id || undefined,
    }),
    onSuccess: () => { invalidate(); setTicketOpen(false); },
  });
  const settleMut = useMutation({
    mutationFn: ({ tableId }: { tableId: string }) => createSettlement(tableId, settleMethod),
    onSuccess: () => {
      invalidateAfterRestaurantSettlement(qc);
      setActionMsg({ type: "success", text: "Settlement ticket created." });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionMsg({ type: "error", text: String(detail || "Settlement failed.") });
    },
  });
  const approveMut = useMutation({
    mutationFn: approveSettlement,
    onSuccess: (res) => {
      invalidateAfterRestaurantSettlement(qc);
      const posted = Number((res as { posted_sales?: number })?.posted_sales ?? 0);
      const skipped = Number((res as { skipped_unlinked?: number })?.skipped_unlinked ?? 0);
      setActionMsg({
        type: "success",
        text: `Settlement approved. Sales posted: ${posted}${skipped ? `, skipped: ${skipped}.` : "."}`,
      });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionMsg({ type: "error", text: String(detail || "Approve settlement failed.") });
    },
  });
  const statusMut = useMutation({ mutationFn: ({ id, status }: { id: string; status: string }) => setTableStatus(id, status), onSuccess: invalidate });
  const closeMut = useMutation({
    mutationFn: ({ tableId, payment }: { tableId: string; payment: string }) => closeTable(tableId, payment),
    onSuccess: (res) => {
      invalidateAfterRestaurantSettlement(qc);
      setCloseOpen(false);
      setClosePreview(null);
      setActionMsg({
        type: "success",
        text: String((res as { message?: string })?.message || "Table closed."),
      });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionMsg({ type: "error", text: String(detail || "Close table failed.") });
    },
  });
  const syncInvMut = useMutation({
    mutationFn: syncTableInvoice,
    onSuccess: async () => {
      invalidate();
      void qc.invalidateQueries({ queryKey: ["invoices"] });
      if (closeTableId) {
        const preview = await fetchClosePreview(closeTableId);
        setClosePreview(preview as Record<string, unknown>);
      }
    },
  });
  const clearTicketsMut = useMutation({
    mutationFn: () => clearTableTickets(kitchenTableId),
    onSuccess: () => { invalidate(); setKitchenTableId(""); },
  });

  const layoutMut = useMutation({
    mutationFn: ({ id, map_x, map_y }: { id: string; map_x: number; map_y: number }) =>
      updateTableLayout(id, { map_x, map_y }),
    onSuccess: invalidate,
  });

  const invProducts = invProductsQ.data?.items ?? [];
  const store = storeQ.data as Record<string, unknown> | undefined;
  const tables = (store?.tables as Record<string, unknown>[]) ?? [];
  const invoiceByTable = (store?.invoice_by_table as Record<string, number>) ?? {};
  const orders = (store?.client_orders as Record<string, unknown>[]) ?? [];
  const tickets = (store?.tickets as Record<string, unknown>[]) ?? (store?.kitchen_tickets as Record<string, unknown>[]) ?? [];
  const settlements = (store?.settlement_tickets as Record<string, unknown>[]) ?? [];
  const served = (store?.served_items as Record<string, unknown>[]) ?? [];
  const dayMenu = (store?.day_menu_items as Record<string, unknown>[]) ?? [];

  const floorTables = useMemo(() => {
    if (floorZone === "all") return tables;
    return tables.filter((t) => String(t.zone || t.section || "").toLowerCase() === floorZone.toLowerCase());
  }, [tables, floorZone]);

  const kitchenTickets = useMemo(() => {
    if (kitchenStation === "all") return tickets;
    return tickets.filter((t) => String(t.station || "assembly") === kitchenStation);
  }, [tickets, kitchenStation]);

  const zones = useMemo(() => {
    const z = new Set(tables.map((t) => String(t.zone || t.section || "main")));
    return ["all", ...Array.from(z)];
  }, [tables]);

  const copyLink = async (tableId: string) => {
    const links = await getTableLinks(tableId);
    await navigator.clipboard.writeText(links.order_url);
    setLinkMsg(`Copied: ${links.order_url}`);
  };

  const openQr = async (tableId: string, name?: string) => {
    const links = await getTableLinks(tableId);
    setQrInfo({ order_url: links.order_url, qr_url: links.qr_url, name });
    setQrOpen(true);
    setLinkMsg(`QR ready for ${name || "table"}`);
  };

  const metrics = metricsQ.data as Record<string, number> | undefined;
  const shift = shiftQ.data as Record<string, unknown> | undefined;
  const expectedCash = Number(shiftForm.opening) - Number(shiftForm.paid_out) + Number(shift?.shift_sales_total ?? 0);
  const variance = Number(shiftForm.actual) - expectedCash;

  const openEditItem = (item: Record<string, unknown>) => {
    setEditItem(item);
    setItemForm({
      name: String(item.name ?? ""),
      price: Number(item.price ?? 0),
      station: String(item.station ?? "assembly"),
      image_url: String(item.image_url ?? ""),
      inventory_product_id: item.inventory_product_id ? String(item.inventory_product_id) : "",
    });
    setShowItemForm(true);
    setTableOpen(false);
  };

  const openCloseDialog = async (tableId: string) => {
    setCloseBusy(true);
    setCloseTableId(tableId);
    setClosePayment("cash");
    try {
      const preview = await fetchClosePreview(tableId);
      setClosePreview(preview as Record<string, unknown>);
      setCloseOpen(true);
    } catch {
      setClosePreview(null);
      setCloseOpen(true);
    } finally {
      setCloseBusy(false);
    }
  };

  const settlementSection = (
    <>
      <Typography variant="subtitle2" sx={{ mb: 1 }}>Cashier payment approval tickets</Typography>
      <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
        <TextField select size="small" label="Payment method" value={settleMethod} onChange={(e) => setSettleMethod(e.target.value)} sx={{ minWidth: 160 }}>
          {PAYMENT_METHODS.map((m) => <MenuItem key={m} value={m}>{m}</MenuItem>)}
        </TextField>
      </Stack>
      <Typography variant="subtitle2" sx={{ mb: 1 }}>Pending</Typography>
      <DataTable
        columns={[
          { id: "table_name", label: "Table" },
          { id: "total", label: "Total", align: "right", render: (r) => formatMoney(Number((r as { total?: number }).total ?? 0)) },
          { id: "payment_method", label: "Method" },
          { id: "status", label: "Status" },
          {
            id: "actions", label: "",
            render: (r) => (r as { status?: string }).status === "pending" ? (
              <Button size="small" variant="contained" onClick={() => approveMut.mutate(String((r as { id: string }).id))}>Approve</Button>
            ) : null,
          },
        ]}
        rows={settlements.filter((s) => (s as { status?: string }).status === "pending")}
        emptyMessage="No pending settlements"
      />
      <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>Approved payment tickets</Typography>
      <DataTable
        columns={[
          { id: "table_name", label: "Table" },
          { id: "total", label: "Total", align: "right", render: (r) => formatMoney(Number((r as { total?: number }).total ?? 0)) },
          { id: "payment_method", label: "Method" },
          { id: "approved_at", label: "Approved" },
        ]}
        rows={settlements.filter((s) => (s as { status?: string }).status === "approved")}
        emptyMessage="No approved settlements yet"
      />
    </>
  );

  const tabs = [
    can("catalog") && {
      id: "catalog",
      label: "Catalog",
      content: (
        <Stack spacing={2}>
          <Typography variant="subtitle1" fontWeight={600}>
            Served Items Catalog (Restaurant Menu Base)
          </Typography>
          <DataTable
            columns={[
              {
                id: "image_url", label: "Photo",
                render: (r: Record<string, unknown>) => r.image_url ? (
                  <Box component="img" src={String(r.image_url)} alt="" sx={{ width: 40, height: 40, objectFit: "cover", borderRadius: 1 }} />
                ) : "—",
              },
              { id: "name", label: "Served item" },
              { id: "price", label: "Price", align: "right" as const, render: (r: Record<string, unknown>) => formatMoney(Number(r.price ?? 0)) },
              { id: "station", label: "Station" },
              {
                id: "inventory_product_id", label: "Inventory link",
                render: (r: Record<string, unknown>) => {
                  const pid = Number(r.inventory_product_id ?? 0);
                  if (!pid) return "—";
                  const p = invProducts.find((x) => x.id === pid);
                  return p?.name ?? `#${pid}`;
                },
              },
              { id: "active", label: "Active", render: (r: Record<string, unknown>) => String(r.active !== false) },
              ...(can("catalog_manage") ? [{
                id: "actions",
                label: "",
                render: (r: Record<string, unknown>) => (
                  <Stack direction="row" spacing={1}>
                    <Button size="small" onClick={() => openEditItem(r)}>Edit</Button>
                    <Button size="small" color="error" onClick={() => delItemMut.mutate(Number(r.id))}>Delete</Button>
                  </Stack>
                ),
              }] : []),
            ]}
            rows={served}
            groupBy={{
              getKey: (r) => String((r as { station?: string }).station ?? "").trim() || "Unassigned",
            }}
          />
        </Stack>
      ),
    },
    (can("menu") || can("qr_orders") || can("settlement")) && {
      id: "menu-qr",
      label: "Menu & QR",
      content: (
        <Stack spacing={3}>
          {can("menu") && (
            <Stack spacing={2}>
              <Typography variant="subtitle2">Today&apos;s menu</Typography>
              <Stack direction="row" spacing={1} flexWrap="wrap">
                <TextField select size="small" label="Add to today" value={menuPick} onChange={(e) => setMenuPick(e.target.value)} sx={{ minWidth: 200 }}>
                  {served.filter((i) => i.active !== false).map((i) => <MenuItem key={String(i.id)} value={String(i.id)}>{String(i.name)}</MenuItem>)}
                </TextField>
                {can("menu_manage") && (
                  <>
                    <Button variant="contained" onClick={() => menuMut.mutate()} disabled={!menuPick}>Add</Button>
                    <Button variant="outlined" color="warning" onClick={() => clearMenuMut.mutate()}>Clear today</Button>
                  </>
                )}
              </Stack>
              <DataTable
                columns={[
                  { id: "name", label: "Today's menu" },
                  { id: "price", label: "Price", align: "right", render: (r) => formatMoney(Number((r as { price?: number }).price ?? 0)) },
                ]}
                rows={dayMenu}
                emptyMessage="No items on today's menu"
              />
            </Stack>
          )}
          {can("qr_orders") && (
            <Stack spacing={2}>
              <Typography variant="subtitle2">Place table order (staff)</Typography>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={1} flexWrap="wrap" useFlexGap>
                <TextField
                  select size="small" label="Table" value={staffOrder.table_id} sx={{ minWidth: 140 }}
                  onChange={(e) => setStaffOrder({ ...staffOrder, table_id: e.target.value })}
                >
                  {tables.map((t) => (
                    <MenuItem key={String(t.id)} value={String(t.id)}>{String(t.name)}</MenuItem>
                  ))}
                </TextField>
                <TextField
                  select size="small" label="Menu item" value={staffOrder.product_id} sx={{ minWidth: 180 }}
                  onChange={(e) => setStaffOrder({ ...staffOrder, product_id: e.target.value })}
                >
                  {(dayMenu.length ? dayMenu : served).map((p) => (
                    <MenuItem key={String(p.id)} value={String(p.id)}>
                      {String(p.name)} · {formatMoney(Number(p.price ?? 0))}
                    </MenuItem>
                  ))}
                </TextField>
                <TextField
                  size="small" label="Qty" type="number" value={staffOrder.quantity} sx={{ width: 90 }}
                  onChange={(e) => setStaffOrder({ ...staffOrder, quantity: e.target.value })}
                />
                <TextField
                  size="small" label="Prep SLA (min)" type="number" value={staffOrder.sla_minutes} sx={{ width: 120 }}
                  onChange={(e) => setStaffOrder({ ...staffOrder, sla_minutes: e.target.value })}
                />
                <TextField
                  select size="small" label="Channel" value={staffOrder.channel} sx={{ minWidth: 120 }}
                  onChange={(e) => setStaffOrder({ ...staffOrder, channel: e.target.value })}
                >
                  {["dine-in", "takeaway", "delivery"].map((c) => (
                    <MenuItem key={c} value={c}>{c}</MenuItem>
                  ))}
                </TextField>
                <TextField
                  size="small" label="Note" value={staffOrder.note} sx={{ minWidth: 160 }}
                  onChange={(e) => setStaffOrder({ ...staffOrder, note: e.target.value })}
                />
                <Button
                  variant="contained"
                  disabled={!staffOrder.table_id || !staffOrder.product_id || staffOrderMut.isPending}
                  onClick={() => staffOrderMut.mutate()}
                >
                  Place order
                </Button>
              </Stack>
              <Typography variant="subtitle2">Client QR orders</Typography>
              <DataTable
                columns={[
                  { id: "title", label: "Order" },
                  { id: "status", label: "Status" },
                  {
                    id: "sla", label: "SLA",
                    render: (r) => {
                      const mins = Number((r as { sla_minutes?: number }).sla_minutes ?? 0);
                      return mins > 0 ? `${mins}m` : "—";
                    },
                  },
                  {
                    id: "actions", label: "",
                    render: (r) => {
                      const id = String((r as { id: string }).id);
                      const st = String((r as { status?: string }).status ?? "");
                      return (
                      <Stack direction="row" spacing={1}>
                        {(st === "new" || st === "accepted") && (
                          <Button size="small" variant="contained" onClick={() => acceptMut.mutate(id)}>Accept</Button>
                        )}
                        {st === "in-prep" && (
                          <Button size="small" onClick={() => orderMut.mutate({ id, status: "ready" })}>Ready</Button>
                        )}
                        {st === "ready" && can("settlement") && (
                          <Button size="small" variant="contained" color="success" disabled={completePostMut.isPending}
                            onClick={() => completePostMut.mutate(id)}>Collect Payment & Post Sale</Button>
                        )}
                        {st === "ready" && !can("settlement") && (
                          <Button size="small" onClick={() => orderMut.mutate({ id, status: "served" })}>Served</Button>
                        )}
                      </Stack>
                      );
                    },
                  },
                ]}
                rows={orders}
                emptyMessage="No client orders"
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
            </Stack>
          )}
          {(can("qr_orders") || can("settlement")) && settlementSection}
        </Stack>
      ),
    },
    (can("tables") || can("floor")) && {
      id: "tables-floor",
      label: "Tables & Floor",
      content: (
        <Stack spacing={3}>
          {can("tables") && (
            <Grid container spacing={2}>
              {tables.map((t) => (
                <Grid item xs={12} sm={6} md={4} key={String(t.id)}>
                  <Card variant="outlined">
                    <CardContent>
                      <Typography fontWeight={700}>{String(t.name)}</Typography>
                      <Typography variant="body2" color="text.secondary">
                        {String(t.status)} · {String(t.seats)} seats · {String(t.zone || "main")}
                      </Typography>
                      {invoiceByTable[String(t.id)] && (
                        <Typography variant="caption" color="primary">
                          Draft invoice #{invoiceByTable[String(t.id)]}
                        </Typography>
                      )}
                      <Stack direction="row" spacing={1} sx={{ mt: 1, flexWrap: "wrap" }}>
                        <Button size="small" onClick={() => copyLink(String(t.id))}>Copy link</Button>
                        <Button size="small" variant="outlined" onClick={() => openQr(String(t.id), String(t.name))}>Open QR</Button>
                        {can("settlement") && (
                          <>
                            <Button size="small" onClick={() => statusMut.mutate({ id: String(t.id), status: "occupied" })}>Occupy</Button>
                            <Button size="small" onClick={() => settleMut.mutate({ tableId: String(t.id) })}>Settle</Button>
                            <Button size="small" color="warning" disabled={closeBusy} onClick={() => openCloseDialog(String(t.id))}>Close</Button>
                          </>
                        )}
                      </Stack>
                    </CardContent>
                  </Card>
                </Grid>
              ))}
              {!tables.length && <Typography color="text.secondary">No tables yet.</Typography>}
            </Grid>
          )}
          {can("floor") && (
            <Stack spacing={2}>
              <Typography variant="subtitle2">Floor map layout</Typography>
              <TextField select size="small" label="Section" value={floorZone} onChange={(e) => setFloorZone(e.target.value)} sx={{ maxWidth: 200 }}>
                {zones.map((z) => <MenuItem key={z} value={z}>{z}</MenuItem>)}
              </TextField>
              <Box sx={{ position: "relative", height: 420, bgcolor: "action.hover", borderRadius: 2, border: 1, borderColor: "divider" }}>
                {floorTables.map((t) => (
                  <Card
                    key={String(t.id)}
                    sx={{
                      position: "absolute",
                      left: `${Number(t.map_x ?? 50)}%`,
                      top: `${Number(t.map_y ?? 50)}%`,
                      transform: "translate(-50%, -50%)",
                      minWidth: 100,
                      cursor: "grab",
                    }}
                    draggable
                    onDragEnd={(e) => {
                      const rect = (e.currentTarget.parentElement as HTMLElement).getBoundingClientRect();
                      const x = Math.round(((e.clientX - rect.left) / rect.width) * 100);
                      const y = Math.round(((e.clientY - rect.top) / rect.height) * 100);
                      layoutMut.mutate({ id: String(t.id), map_x: x, map_y: y });
                    }}
                  >
                    <CardContent sx={{ py: 1, "&:last-child": { pb: 1 } }}>
                      <Typography variant="body2" fontWeight={700}>{String(t.name)}</Typography>
                      <Typography variant="caption">{String(t.status)}</Typography>
                    </CardContent>
                  </Card>
                ))}
              </Box>
            </Stack>
          )}
        </Stack>
      ),
    },
    can("kitchen") && {
      id: "kitchen",
      label: "Kitchen",
      content: (
        <>
          <Stack direction="row" spacing={1} sx={{ mb: 2 }} flexWrap="wrap">
            <TextField select size="small" label="Station" value={kitchenStation} onChange={(e) => setKitchenStation(e.target.value)} sx={{ minWidth: 140 }}>
              <MenuItem value="all">All stations</MenuItem>
              {STATIONS.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
            </TextField>
            <TextField select size="small" label="Table" value={kitchenTableId} onChange={(e) => setKitchenTableId(e.target.value)} sx={{ minWidth: 140 }}>
              <MenuItem value="">Select table</MenuItem>
              {tables.map((t) => <MenuItem key={String(t.id)} value={String(t.id)}>{String(t.name)}</MenuItem>)}
            </TextField>
            {can("kitchen_manage") && (
              <>
                <Button variant="outlined" onClick={() => setTicketOpen(true)}>Manual ticket</Button>
                <Button variant="contained" disabled={!kitchenTableId} onClick={() => syncInvMut.mutate(kitchenTableId)}>Create Invoice for Table</Button>
                <Button variant="outlined" color="warning" disabled={!kitchenTableId || closeBusy}
                  onClick={() => openCloseDialog(kitchenTableId)}>Close Table Tab</Button>
                <Button variant="outlined" color="error" disabled={!kitchenTableId}
                  onClick={() => clearTicketsMut.mutate()}>Clear Table Tickets</Button>
              </>
            )}
          </Stack>
          <Typography variant="subtitle1" fontWeight={600} sx={{ mb: 1 }}>Kitchen Queue</Typography>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>Ready board</Typography>
          <Stack direction="row" spacing={1} sx={{ mb: 2, flexWrap: "wrap" }}>
            {((readyQ.data as { ready?: Record<string, unknown>[] })?.ready ?? []).map((t) => (
              <Alert key={String(t.id)} severity="success">{String(t.product_name || t.title)}</Alert>
            ))}
          </Stack>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>Recently served</Typography>
          <Stack direction="row" spacing={1} sx={{ mb: 2, flexWrap: "wrap" }}>
            {((readyQ.data as { recently_served?: Record<string, unknown>[] })?.recently_served ?? []).map((t) => (
              <Alert key={String(t.id)} severity="info">{String(t.product_name || t.title)}</Alert>
            ))}
          </Stack>
          <DataTable
            columns={[
              { id: "product_name", label: "Item" },
              { id: "status", label: "Status" },
              { id: "station", label: "Station" },
              {
                id: "sla", label: "SLA",
                render: (r) => {
                  const mins = Number((r as { sla_minutes?: number }).sla_minutes ?? 0);
                  const started = String((r as { prep_started_at?: string }).prep_started_at || "");
                  if (!mins) return "—";
                  if (!started) return `${mins}m`;
                  const elapsed = Math.max(0, Math.round((Date.now() - new Date(started).getTime()) / 60000));
                  const left = mins - elapsed;
                  return left >= 0 ? `${left}m left` : `${Math.abs(left)}m late`;
                },
              },
              {
                id: "actions", label: "",
                render: (r) => {
                  const id = String((r as { id: string }).id);
                  return (
                  <Stack direction="row" spacing={1}>
                    <Button size="small" onClick={() => ticketMut.mutate({ id, status: "in-prep" })}>Prep</Button>
                    <Button size="small" variant="contained" onClick={() => ticketMut.mutate({ id, status: "ready" })}>Ready</Button>
                    <Button size="small" onClick={() => ticketMut.mutate({ id, status: "served" })}>Served</Button>
                    <Button size="small" variant="outlined" disabled={postSaleMut.isPending}
                      onClick={() => postSaleMut.mutate(id)}>Post Sale</Button>
                    {can("kitchen_manage") && (
                      <Button size="small" color="error" onClick={() => ticketMut.mutate({ id, status: "void" })}>Void</Button>
                    )}
                  </Stack>
                  );
                },
              },
            ]}
            rows={kitchenTickets}
            emptyMessage="No kitchen tickets"
            groupBy={{
              getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
            }}
          />
        </>
      ),
    },
    can("shift") && {
      id: "shift",
      label: "Shift",
      content: (
        <Stack spacing={2}>
          <Typography variant="subtitle1" fontWeight={600}>Shift Close (Industry Standard)</Typography>
          <KpiGrid items={[
            { label: "Shift sales", value: formatMoney(Number(shift?.shift_sales_total ?? 0)) },
            { label: "Approved settlements", value: String(shift?.approved_settlements ?? 0) },
            { label: "Open tables", value: String(metrics?.open_tables ?? 0) },
            { label: "Kitchen queue", value: String(metrics?.open_tickets ?? 0) },
          ]} />
          <Stack direction="row" spacing={2} flexWrap="wrap">
            <TextField type="number" label="Opening float" size="small" value={shiftForm.opening}
              onChange={(e) => setShiftForm({ ...shiftForm, opening: +e.target.value })} />
            <TextField type="number" label="Paid out" size="small" value={shiftForm.paid_out}
              onChange={(e) => setShiftForm({ ...shiftForm, paid_out: +e.target.value })} />
            <TextField type="number" label="Actual cash" size="small" value={shiftForm.actual}
              onChange={(e) => setShiftForm({ ...shiftForm, actual: +e.target.value })} />
            <TextField label="Manager note" size="small" value={shiftForm.manager_note}
              onChange={(e) => setShiftForm({ ...shiftForm, manager_note: e.target.value })} sx={{ minWidth: 240, flex: 1 }} />
          </Stack>
          <Alert severity={Math.abs(variance) < 1 ? "success" : "warning"}>
            Expected cash: {formatMoney(expectedCash)} · Variance: {formatMoney(variance)}
          </Alert>
          <Button variant="outlined" onClick={() => shift && exportShiftCsv(shift, {
            opening: shiftForm.opening,
            paid_out: shiftForm.paid_out,
            actual: shiftForm.actual,
            manager_note: shiftForm.manager_note,
          })}>Export Shift Report (CSV)</Button>
        </Stack>
      ),
    },
  ].filter(Boolean) as { id: string; label: string; content: React.ReactNode }[];

  return (
    <div>
      <PageHeader title="Restaurant Operations" />
      {linkMsg && <Alert severity="success" sx={{ mb: 2 }} onClose={() => setLinkMsg("")}>{linkMsg}</Alert>}
      {actionMsg && (
        <Alert severity={actionMsg.type} sx={{ mb: 2 }} onClose={() => setActionMsg(null)}>{actionMsg.text}</Alert>
      )}

      {(can("tables") || can("catalog_manage")) && (
        <Stack direction="row" spacing={1} sx={{ mb: 2 }} flexWrap="wrap" useFlexGap>
          {can("tables") && (
            <Button
              variant={tableOpen ? "contained" : "outlined"}
              startIcon={<AddIcon />}
              onClick={() => { setTableOpen((v) => !v); setShowItemForm(false); }}
            >
              {tableOpen ? "Hide table form" : "Add table"}
            </Button>
          )}
          {can("catalog_manage") && (
            <Button
              variant={showItemForm ? "contained" : "outlined"}
              onClick={() => {
                setEditItem(null);
                setItemForm({ name: "", price: 0, station: "assembly", image_url: "", inventory_product_id: "" });
                setShowItemForm((v) => !v);
                setTableOpen(false);
              }}
            >
              {showItemForm ? "Hide menu form" : "Add menu item"}
            </Button>
          )}
        </Stack>
      )}

      {tableOpen && can("tables") && (
        <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 2 }}>
          <Typography fontWeight={700} sx={{ mb: 1 }}>New Table</Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2} flexWrap="wrap" useFlexGap>
            <TextField label="Name" value={tableForm.name} onChange={(e) => setTableForm({ ...tableForm, name: e.target.value })} required sx={{ minWidth: 160 }} />
            <TextField label="Seats" type="number" value={tableForm.seats} onChange={(e) => setTableForm({ ...tableForm, seats: +e.target.value })} sx={{ width: 100 }} />
            <TextField label="Zone" value={tableForm.zone} onChange={(e) => setTableForm({ ...tableForm, zone: e.target.value })} sx={{ minWidth: 120 }} />
            <Button variant="contained" onClick={() => tableMut.mutate()} disabled={!tableForm.name.trim() || tableMut.isPending}>Create</Button>
          </Stack>
        </Box>
      )}

      {showItemForm && can("catalog_manage") && (
        <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 2 }}>
          <Typography fontWeight={700} sx={{ mb: 1 }}>{editItem ? "Edit Served Item" : "Add Served Item"}</Typography>
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
            Link an inventory product so settlement can post sales and update stock.
          </Typography>
          <Stack spacing={2}>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <TextField label="Name" value={itemForm.name} onChange={(e) => setItemForm({ ...itemForm, name: e.target.value })} required fullWidth />
              <TextField label="Price" type="number" value={itemForm.price} onChange={(e) => setItemForm({ ...itemForm, price: +e.target.value })} sx={{ width: 140 }} />
              <TextField select label="Station" value={itemForm.station} onChange={(e) => setItemForm({ ...itemForm, station: e.target.value })} sx={{ minWidth: 140 }}>
                {STATIONS.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
              </TextField>
            </Stack>
            <TextField select label="Inventory link" value={itemForm.inventory_product_id}
              onChange={(e) => setItemForm({ ...itemForm, inventory_product_id: e.target.value })} fullWidth>
              <MenuItem value="">Not linked</MenuItem>
              {invProducts.map((p) => (
                <MenuItem key={p.id} value={String(p.id)}>{p.name} · {formatMoney(p.price)}</MenuItem>
              ))}
            </TextField>
            {itemForm.image_url && (
              <Box component="img" src={itemForm.image_url} alt="" sx={{ width: "100%", maxHeight: 160, objectFit: "cover", borderRadius: 1 }} />
            )}
            <FileUpload
              category="restaurant"
              label="Upload food photo"
              accept="image/*"
              onComplete={(r) => setItemForm({ ...itemForm, image_url: r.public_url || "" })}
            />
            <Stack direction="row" spacing={1}>
              <Button variant="contained" onClick={() => itemMut.mutate()} disabled={!itemForm.name.trim() || itemMut.isPending}>Save</Button>
              <Button onClick={() => { setShowItemForm(false); setEditItem(null); }}>Cancel</Button>
            </Stack>
          </Stack>
        </Box>
      )}

      <KpiGrid items={[
        { label: "QR Tables", value: String(metrics?.open_tables ?? 0) },
        { label: "Open Kitchen Tickets", value: String(metrics?.open_tickets ?? 0) },
        { label: "QR orders", value: String(metrics?.pending_qr_orders ?? 0) },
        { label: "Settlements", value: String(metrics?.pending_settlements ?? 0) },
      ]} />

      <SectionTabs tabs={tabs} />

      <Dialog open={closeOpen} onClose={() => setCloseOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>Close table — {String(closePreview?.table_name ?? closeTableId)}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            {closePreview ? (
              <>
                <Typography>Subtotal: {formatMoney(Number(closePreview.subtotal ?? 0))}</Typography>
                <Typography>VAT ({Number(closePreview.vat_percent ?? 0)}%): {formatMoney(Number(closePreview.vat_amount ?? 0))}</Typography>
                <Typography fontWeight={700}>Total: {formatMoney(Number(closePreview.total ?? 0))}</Typography>
                {Number(closePreview.unsynced_count ?? 0) > 0 && (
                  <Alert severity="warning">
                    {Number(closePreview.unsynced_count)} ticket(s) not yet on invoice.
                    <Button size="small" sx={{ ml: 1 }} onClick={() => syncInvMut.mutate(closeTableId)} disabled={syncInvMut.isPending}>
                      Sync invoice
                    </Button>
                  </Alert>
                )}
              </>
            ) : (
              <Typography color="text.secondary">Could not load preview — you can still close the table.</Typography>
            )}
            <TextField select label="Payment method" value={closePayment} onChange={(e) => setClosePayment(e.target.value)} fullWidth>
              {PAYMENT_METHODS.map((m) => <MenuItem key={m} value={m}>{m}</MenuItem>)}
            </TextField>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setCloseOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            color="warning"
            disabled={closeMut.isPending}
            onClick={() => closeMut.mutate({ tableId: closeTableId, payment: closePayment })}
          >
            Confirm close & pay
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={ticketOpen} onClose={() => setTicketOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Manual kitchen ticket</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField label="Item name" value={ticketForm.product_name} onChange={(e) => setTicketForm({ ...ticketForm, product_name: e.target.value })} fullWidth />
            <TextField label="Qty" type="number" value={ticketForm.quantity} onChange={(e) => setTicketForm({ ...ticketForm, quantity: +e.target.value })} fullWidth />
            <TextField label="Unit price" type="number" value={ticketForm.unit_price} onChange={(e) => setTicketForm({ ...ticketForm, unit_price: +e.target.value })} fullWidth />
            <TextField select label="Station" value={ticketForm.station} onChange={(e) => setTicketForm({ ...ticketForm, station: e.target.value })} fullWidth>
              {STATIONS.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
            </TextField>
            <TextField select label="Table (optional)" value={ticketForm.table_id} onChange={(e) => setTicketForm({ ...ticketForm, table_id: e.target.value })} fullWidth>
              <MenuItem value="">None</MenuItem>
              {tables.map((t) => <MenuItem key={String(t.id)} value={String(t.id)}>{String(t.name)}</MenuItem>)}
            </TextField>
            <TextField label="Note" value={ticketForm.note} onChange={(e) => setTicketForm({ ...ticketForm, note: e.target.value })} fullWidth />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setTicketOpen(false)}>Cancel</Button>
          <Button variant="contained" onClick={() => manualTicketMut.mutate()} disabled={!ticketForm.product_name.trim()}>Create ticket</Button>
        </DialogActions>
      </Dialog>

      <Dialog open={qrOpen} onClose={() => setQrOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>Table QR{qrInfo?.name ? ` — ${qrInfo.name}` : ""}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} alignItems="center" sx={{ py: 1 }}>
            {qrInfo?.qr_url ? (
              <Box component="img" src={qrInfo.qr_url} alt="Table QR" sx={{ width: 220, height: 220 }} />
            ) : null}
            <Typography variant="caption" color="text.secondary" sx={{ wordBreak: "break-all", textAlign: "center" }}>
              {qrInfo?.order_url}
            </Typography>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setQrOpen(false)}>Close</Button>
          <Button
            variant="contained"
            onClick={async () => {
              if (qrInfo?.order_url) {
                await navigator.clipboard.writeText(qrInfo.order_url);
                setLinkMsg(`Copied: ${qrInfo.order_url}`);
              }
            }}
          >
            Copy link
          </Button>
        </DialogActions>
      </Dialog>
    </div>
  );
}
