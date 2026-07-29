import { useEffect, useMemo, useState } from "react";
import {
  Alert, Autocomplete, Box, Button, Chip, Divider, FormControlLabel, IconButton, MenuItem,
  Paper, Stack, Switch, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";
import PrintIcon from "@mui/icons-material/Print";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import {
  addInvoiceLine, cancelInvoice, confirmInvoice, createInvoice, deleteInvoice,
  downloadInvoicePdfBlob, exportInvoicePdf, fetchInvoice, fetchInvoiceProducts, fetchInvoices, Invoice,
  markInvoicePaid, openPdfForPrint, removeInvoiceLine, triggerPdfDownload,
  updateInvoiceDraftSettings,
} from "@/services/invoices";
import { Product } from "@/services/inventory";
import { useAuthStore } from "@/store/authStore";
import { apiErrorMessage, formatDate, formatMoney } from "@/utils/format";
import { invalidateAfterInvoice } from "@/utils/queryInvalidation";

const statusColor: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default",
  confirmed: "info",
  paid: "success",
  cancelled: "error",
};

const STATUS_GROUP_ORDER = ["draft", "confirmed", "paid", "cancelled"];

type DraftLine = {
  id: string;
  product_id: number;
  product_name: string;
  quantity: number;
  unit_price: number;
  description: string;
};

function normStatus(s?: string) {
  return String(s ?? "").toLowerCase();
}

function previewTotals(lines: DraftLine[], vatPct: number, discPct: number) {
  const subtotal = lines.reduce((s, l) => s + l.quantity * l.unit_price, 0);
  const disc = Math.max(0, Math.min(100, discPct));
  const discountAmount = subtotal * (disc / 100);
  const net = subtotal - discountAmount;
  const vat = Math.max(0, vatPct);
  const vatAmount = net * (vat / 100);
  return {
    subtotal: Math.round(subtotal * 100) / 100,
    discountAmount: Math.round(discountAmount * 100) / 100,
    vatAmount: Math.round(vatAmount * 100) / 100,
    total: Math.round((net + vatAmount) * 100) / 100,
  };
}

export default function InvoicesPage() {
  const qc = useQueryClient();
  const profile = useAuthStore((s) => s.profile);
  const branding = useAuthStore((s) => s.branding);
  const workspaceVat = Number(profile?.vat_percent ?? 16);
  const dueDays = Number(profile?.default_invoice_due_days ?? 30);
  const issuerLegal = String(branding?.legal_name || profile?.business_name || "").trim();
  const issuerAddr = String(branding?.invoice_address || "").trim();
  const issuerPhone = String(branding?.contact || "").trim();
  const issuerTin = String(branding?.tax_id || "").trim();
  const issuerEmail = String(branding?.support_email || "").trim();
  const missingBiz: string[] = [];
  if (!issuerAddr) missingBiz.push("address");
  if (!issuerPhone) missingBiz.push("phone");
  if (!issuerTin) missingBiz.push("TIN");
  const bizHint = missingBiz.length
    ? `Add business ${missingBiz.join(", ")} in Admin Portal → Business Details so invoices print correctly.`
    : "";
  const issuerMeta = [issuerPhone && `Tel ${issuerPhone}`, issuerTin && `TIN ${issuerTin}`, issuerEmail]
    .filter(Boolean)
    .join(" · ");

  const [view, setView] = useState<"list" | "detail">("list");
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [listSearchInput, setListSearchInput] = useState("");
  const [listSearch, setListSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [detailId, setDetailId] = useState<number | null>(null);
  const [invMsg, setInvMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Create form (Flet New Invoice card)
  const [customer, setCustomer] = useState("");
  const [createEmail, setCreateEmail] = useState("");
  const [createAddress, setCreateAddress] = useState("");
  const [createDue, setCreateDue] = useState("");
  const [createNotes, setCreateNotes] = useState("");
  const [createVat, setCreateVat] = useState(workspaceVat > 0);
  const [createVatPct, setCreateVatPct] = useState(String(workspaceVat));
  const [createDiscountPct, setCreateDiscountPct] = useState("0");
  const [createAffectsBusiness, setCreateAffectsBusiness] = useState(true);
  const [draftLines, setDraftLines] = useState<DraftLine[]>([]);
  const [formProduct, setFormProduct] = useState("");
  const [formQty, setFormQty] = useState("1");
  const [formPrice, setFormPrice] = useState("");
  const [formDesc, setFormDesc] = useState("");
  const [formLineHint, setFormLineHint] = useState("");
  const [formErr, setFormErr] = useState("");

  // Detail draft line editor
  const [lineProduct, setLineProduct] = useState("");
  const [lineQty, setLineQty] = useState("1");
  const [linePrice, setLinePrice] = useState("");
  const [lineDesc, setLineDesc] = useState("");
  const [lineHint, setLineHint] = useState("");
  const [draftVatOn, setDraftVatOn] = useState(workspaceVat > 0);
  const [draftVat, setDraftVat] = useState(String(workspaceVat));
  const [draftDiscount, setDraftDiscount] = useState("0");
  const [draftAffectsBusiness, setDraftAffectsBusiness] = useState(true);

  const { data, isLoading, error } = useQuery({
    queryKey: ["invoices", page + 1, pageSize, listSearch, statusFilter],
    queryFn: () => fetchInvoices(page + 1, pageSize, listSearch, statusFilter === "all" ? "" : statusFilter),
  });

  useEffect(() => {
    const t = setTimeout(() => {
      setListSearch(listSearchInput.trim());
      setPage(0);
    }, 300);
    return () => clearTimeout(t);
  }, [listSearchInput]);

  const detailQ = useQuery({
    queryKey: ["invoices", detailId],
    queryFn: () => fetchInvoice(detailId!),
    enabled: detailId != null && view === "detail",
  });

  const productsQ = useQuery({
    queryKey: ["invoices", "products", "invoice-catalog"],
    queryFn: () => fetchInvoiceProducts(1, 200),
  });

  const inv = detailQ.data;
  const products = (productsQ.data?.items ?? []) as Product[];
  const formSelected = products.find((p) => String(p.id) === formProduct) ?? null;
  const lineSelected = products.find((p) => String(p.id) === lineProduct) ?? null;

  useEffect(() => {
    if (inv) {
      const vp = Number(inv.vat_percent ?? workspaceVat);
      setDraftVat(String(vp));
      setDraftVatOn(vp > 0);
      setDraftDiscount(String(inv.discount_percent ?? 0));
      setDraftAffectsBusiness(inv.affects_business !== false);
    }
  }, [inv?.id, inv?.vat_percent, inv?.discount_percent, inv?.affects_business, workspaceVat]);

  const createPreview = useMemo(() => {
    const vat = createVat ? Number(createVatPct || 0) : 0;
    const disc = Number(createDiscountPct || 0);
    return previewTotals(draftLines, vat, disc);
  }, [draftLines, createVat, createVatPct, createDiscountPct]);

  const openDetail = (id: number) => {
    setDetailId(id);
    setView("detail");
    setInvMsg(null);
  };

  const showList = () => {
    setView("list");
    setDetailId(null);
  };

  const onPickFormProduct = (id: string) => {
    setFormProduct(id);
    const p = products.find((x) => String(x.id) === id);
    if (!p) {
      setFormLineHint("");
      return;
    }
    setFormPrice(String(p.price ?? ""));
    const low = p.is_low_stock || (p.min_stock != null && p.stock <= p.min_stock);
    setFormLineHint(
      `Catalog rate: ${formatMoney(p.price)}  |  Stock: ${p.stock}${low ? " (low)" : ""}`,
    );
  };

  const onPickDetailProduct = (id: string) => {
    setLineProduct(id);
    const p = products.find((x) => String(x.id) === id);
    if (!p) {
      setLineHint("");
      return;
    }
    setLinePrice(String(p.price ?? ""));
    const low = p.is_low_stock || (p.min_stock != null && p.stock <= p.min_stock);
    setLineHint(
      `Catalog price: ${formatMoney(p.price)}  |  Stock: ${p.stock}${low ? " (low)" : ""}`,
    );
  };

  const addDraftLine = () => {
    setFormErr("");
    if (!formProduct) {
      setFormErr("Select an item from the catalog.");
      return;
    }
    const p = products.find((x) => String(x.id) === formProduct);
    if (!p) {
      setFormErr("Product not found.");
      return;
    }
    const qty = Number(formQty);
    const price = formPrice !== "" ? Number(formPrice) : Number(p.price);
    if (!(qty > 0)) {
      setFormErr("Quantity must be greater than 0.");
      return;
    }
    if (!(price >= 0) || Number.isNaN(price)) {
      setFormErr("Enter a valid rate.");
      return;
    }
    setDraftLines((prev) => [
      ...prev,
      {
        id: `${p.id}-${Date.now()}`,
        product_id: p.id,
        product_name: p.name,
        quantity: qty,
        unit_price: price,
        description: formDesc.trim(),
      },
    ]);
    setFormProduct("");
    setFormQty("1");
    setFormPrice("");
    setFormDesc("");
    setFormLineHint("");
  };

  const createMut = useMutation({
    mutationFn: async () => {
      if (!customer.trim()) throw new Error("Customer name is required.");
      if (!draftLines.length) throw new Error("Add at least one line item from the catalog.");
      const disc = Number(createDiscountPct || 0);
      if (disc < 0 || disc > 100) throw new Error("Discount must be between 0 and 100.");
      if (createDue.trim()) {
        const d = Date.parse(createDue);
        if (Number.isNaN(d)) throw new Error("Use YYYY-MM-DD for due date.");
      }
      const created = await createInvoice({
        customer_name: customer.trim(),
        customer_email: createEmail,
        customer_address: createAddress,
        notes: createNotes,
        due_date: createDue.trim() || undefined,
        vat_percent: createVat ? Number(createVatPct) : 0,
        discount_percent: disc,
        affects_business: createAffectsBusiness,
      });
      let invRow = created as Invoice;
      for (const row of draftLines) {
        invRow = (await addInvoiceLine(invRow.id, {
          product_id: row.product_id,
          product_name: row.product_name,
          quantity: row.quantity,
          unit_price: row.unit_price,
          description: row.description,
        })) as Invoice;
      }
      try { await exportInvoicePdf(invRow.id); } catch { /* Flet auto-PDF best-effort */ }
      return invRow;
    },
    onSuccess: (invRow) => {
      invalidateAfterInvoice(qc);
      setCustomer("");
      setCreateEmail("");
      setCreateAddress("");
      setCreateDue("");
      setCreateNotes("");
      setCreateDiscountPct("0");
      setCreateAffectsBusiness(true);
      setCreateVat(workspaceVat > 0);
      setCreateVatPct(String(workspaceVat));
      setDraftLines([]);
      setFormErr("");
      setInvMsg({ type: "success", text: "Invoice saved." });
      openDetail(invRow.id);
    },
    onError: (err) => setInvMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const settingsMut = useMutation({
    mutationFn: () => updateInvoiceDraftSettings(detailId!, {
      vat_percent: draftVatOn ? Number(draftVat) : 0,
      discount_percent: Number(draftDiscount),
      affects_business: draftAffectsBusiness,
    }),
    onSuccess: () => {
      invalidateAfterInvoice(qc);
      setInvMsg({ type: "success", text: "Draft settings applied." });
    },
    onError: (err) => setInvMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const addLineMut = useMutation({
    mutationFn: () => {
      const p = products.find((x) => String(x.id) === lineProduct);
      return addInvoiceLine(detailId!, {
        product_id: Number(lineProduct),
        product_name: p?.name,
        quantity: Number(lineQty),
        ...(linePrice !== "" ? { unit_price: Number(linePrice) } : {}),
        ...(lineDesc ? { description: lineDesc } : {}),
      });
    },
    onSuccess: () => {
      invalidateAfterInvoice(qc);
      setLineProduct("");
      setLineQty("1");
      setLinePrice("");
      setLineDesc("");
      setLineHint("");
      setInvMsg({ type: "success", text: "Line added." });
    },
    onError: (err) => setInvMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const removeLineMut = useMutation({
    mutationFn: (lineId: number) => removeInvoiceLine(detailId!, lineId),
    onSuccess: () => { invalidateAfterInvoice(qc); },
    onError: (err) => setInvMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const pdfMut = useMutation({
    mutationFn: async (mode: "download" | "print") => {
      if (!detailId) return;
      const blob = await downloadInvoicePdfBlob(detailId);
      const name = `${inv?.invoice_number || `invoice-${detailId}`}.pdf`.replace(/\//g, "-");
      if (mode === "print") openPdfForPrint(blob);
      else triggerPdfDownload(blob, name);
      return mode;
    },
    onSuccess: (mode) => {
      invalidateAfterInvoice(qc);
      setInvMsg({
        type: "success",
        text: mode === "print"
          ? "PDF opened — use Print in the viewer."
          : "Invoice PDF downloaded.",
      });
    },
    onError: (err) => setInvMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const listPdfMut = useMutation({
    mutationFn: async (id: number) => {
      const blob = await downloadInvoicePdfBlob(id);
      triggerPdfDownload(blob, `invoice-${id}.pdf`);
    },
    onSuccess: () => setInvMsg({ type: "success", text: "Invoice PDF downloaded." }),
    onError: (err) => setInvMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const actionMut = useMutation({
    mutationFn: async (action: "confirm" | "paid" | "cancel" | "delete") => {
      if (!detailId) return;
      if (action === "confirm") {
        const res = await confirmInvoice(detailId);
        try { await exportInvoicePdf(detailId); } catch { /* best-effort */ }
        return res;
      }
      if (action === "paid") {
        const res = await markInvoicePaid(detailId);
        try { await exportInvoicePdf(detailId); } catch { /* best-effort */ }
        return res;
      }
      if (action === "cancel") return cancelInvoice(detailId);
      return deleteInvoice(detailId);
    },
    onSuccess: (_res, action) => {
      invalidateAfterInvoice(qc);
      if (action === "delete") {
        showList();
        setInvMsg({ type: "success", text: "Invoice deleted." });
      } else {
        setInvMsg({ type: "success", text: `Invoice ${action} completed.` });
      }
    },
    onError: (err) => setInvMsg({ type: "error", text: apiErrorMessage(err) }),
  });

  const isDraft = normStatus(inv?.status) === "draft";
  const st = normStatus(inv?.status);

  if (view === "detail" && detailId != null) {
    return (
      <div>
        <PageHeader
          title={inv?.invoice_number ? `Invoice ${inv.invoice_number}` : "Invoice"}
          actions={
            <Button startIcon={<ArrowBackIcon />} onClick={showList}>Back</Button>
          }
        />
        {invMsg && (
          <Alert severity={invMsg.type} sx={{ mb: 2 }} onClose={() => setInvMsg(null)}>{invMsg.text}</Alert>
        )}
        {detailQ.isLoading && <Typography>Loading…</Typography>}
        {inv && (
          <Stack spacing={2}>
            {bizHint && <Alert severity="warning">{bizHint}</Alert>}
            <Paper variant="outlined" sx={{ p: 2 }}>
              <Stack direction={{ xs: "column", sm: "row" }} justifyContent="space-between" spacing={2}>
                <Box>
                  <Typography color="error.main" fontWeight={700} fontSize={18}>{inv.invoice_number}</Typography>
                  {(issuerLegal || issuerAddr || issuerMeta) && (
                    <Box sx={{ mb: 1.5 }}>
                      {issuerLegal && (
                        <Typography variant="body2" color="text.secondary" fontWeight={600}>
                          From: {issuerLegal}
                        </Typography>
                      )}
                      {issuerAddr.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => (
                        <Typography key={line} variant="body2" color="text.secondary">{line}</Typography>
                      ))}
                      {issuerMeta && (
                        <Typography variant="body2" color="text.secondary">{issuerMeta}</Typography>
                      )}
                    </Box>
                  )}
                  <Typography fontWeight={600}>{inv.customer_name}</Typography>
                  <Typography variant="body2" color="text.secondary">{inv.customer_email || "—"}</Typography>
                  <Typography variant="body2" color="text.secondary">{inv.customer_address || "—"}</Typography>
                  <Typography variant="body2" color="text.secondary">
                    Due: {inv.due_date ? formatDate(inv.due_date) : "—"}
                  </Typography>
                  {inv.notes && (
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                      Notes: {inv.notes}
                    </Typography>
                  )}
                </Box>
                <Stack alignItems={{ xs: "flex-start", sm: "flex-end" }} spacing={0.5}>
                  <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap>
                    <Chip size="small" label={inv.status} color={statusColor[st] ?? "default"} />
                    {inv.affects_business === false && (
                      <Chip size="small" label="Document only" variant="outlined" color="warning" />
                    )}
                  </Stack>
                  <Typography variant="body2" color="text.secondary">{formatDate(inv.created_at)}</Typography>
                </Stack>
              </Stack>
              <Divider sx={{ my: 2 }} />
              <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                {isDraft && (
                  <Button variant="contained" color="success" onClick={() => actionMut.mutate("confirm")} disabled={actionMut.isPending}>
                    Confirm
                  </Button>
                )}
                {st === "confirmed" && (
                  <Button variant="contained" color="warning" onClick={() => actionMut.mutate("paid")} disabled={actionMut.isPending}>
                    Mark Paid
                  </Button>
                )}
                {(st === "draft" || st === "confirmed") && (
                  <Button color="error" variant="outlined" onClick={() => actionMut.mutate("cancel")} disabled={actionMut.isPending}>
                    Cancel
                  </Button>
                )}
                {isDraft && (
                  <Button color="error" variant="outlined" onClick={() => actionMut.mutate("delete")} disabled={actionMut.isPending}>
                    Delete
                  </Button>
                )}
                <Button
                  variant="contained"
                  startIcon={<PictureAsPdfIcon />}
                  onClick={() => pdfMut.mutate("download")}
                  disabled={pdfMut.isPending}
                >
                  Generate PDF
                </Button>
                <Button
                  startIcon={<PrintIcon />}
                  onClick={() => pdfMut.mutate("print")}
                  disabled={pdfMut.isPending}
                >
                  Print
                </Button>
              </Stack>
            </Paper>

            {isDraft && (
              <Paper variant="outlined" sx={{ p: 2 }}>
                <Typography fontWeight={600} sx={{ mb: 1 }}>Tax, discount & business impact</Typography>
                <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap" useFlexGap>
                  <FormControlLabel
                    control={<Switch checked={draftVatOn} onChange={(e) => setDraftVatOn(e.target.checked)} />}
                    label="Include VAT"
                  />
                  {draftVatOn && (
                    <TextField label="VAT %" type="number" size="small" value={draftVat} onChange={(e) => setDraftVat(e.target.value)} sx={{ width: 120 }} />
                  )}
                  <TextField label="Discount %" type="number" size="small" value={draftDiscount} onChange={(e) => setDraftDiscount(e.target.value)} sx={{ width: 120 }} />
                  <FormControlLabel
                    control={
                      <Switch
                        checked={draftAffectsBusiness}
                        onChange={(e) => setDraftAffectsBusiness(e.target.checked)}
                      />
                    }
                    label="Affect business metrics"
                  />
                  <Button size="small" variant="outlined" onClick={() => settingsMut.mutate()} disabled={settingsMut.isPending}>
                    Apply settings
                  </Button>
                </Stack>
                <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1 }}>
                  When off, confirming this invoice will not change revenue, stock, or accounts.
                </Typography>
              </Paper>
            )}

            {!isDraft && inv.affects_business === false && (
              <Alert severity="info">
                This invoice is document-only — it was not counted in revenue, stock, or accounts.
              </Alert>
            )}

            <Paper variant="outlined" sx={{ p: 2 }}>
              <Typography fontWeight={600} sx={{ mb: 1 }}>Line items</Typography>
              <DataTable
                columns={[
                  {
                    id: "product_name",
                    label: "Product",
                    render: (r) => {
                      const row = r as { product_name?: string; description?: string };
                      return (
                        <Box>
                          <Typography variant="body2">{row.product_name || "—"}</Typography>
                          {row.description ? (
                            <Typography variant="caption" color="text.secondary">{row.description}</Typography>
                          ) : null}
                        </Box>
                      );
                    },
                  },
                  { id: "quantity", label: "Qty", align: "right" },
                  {
                    id: "unit_price",
                    label: "Price",
                    align: "right",
                    render: (r) => formatMoney(Number((r as { unit_price?: number }).unit_price ?? 0)),
                  },
                  {
                    id: "line_total",
                    label: "Total",
                    align: "right",
                    render: (r) => formatMoney(Number((r as { line_total?: number }).line_total ?? 0)),
                  },
                  ...(isDraft ? [{
                    id: "rm",
                    label: "",
                    render: (r: Record<string, unknown>) => (
                      <Button size="small" color="error" onClick={() => removeLineMut.mutate(Number(r.id))}>Remove</Button>
                    ),
                  }] : []),
                ]}
                rows={(inv.lines ?? []) as unknown as Record<string, unknown>[]}
                emptyMessage="No line items"
              />
              {isDraft && (
                <Stack spacing={1} sx={{ mt: 2 }}>
                  <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="flex-start">
                    <Autocomplete
                      options={products}
                      getOptionLabel={(p) => `${p.name} — ${formatMoney(p.price)}`}
                      filterOptions={(opts, { inputValue }) => {
                        const q = inputValue.trim().toLowerCase();
                        if (!q) return opts;
                        return opts.filter((p) => p.name.toLowerCase().includes(q));
                      }}
                      value={lineSelected}
                      onChange={(_e, value) => onPickDetailProduct(value ? String(value.id) : "")}
                      isOptionEqualToValue={(a, b) => a.id === b.id}
                      size="small"
                      sx={{ flex: 2, minWidth: 220 }}
                      renderInput={(params) => (
                        <TextField {...params} label="Product" placeholder="Type to search by name…" />
                      )}
                    />
                    <TextField label="Qty" type="number" value={lineQty} onChange={(e) => setLineQty(e.target.value)} size="small" sx={{ width: 90 }} />
                    <TextField label="Unit price" type="number" value={linePrice} onChange={(e) => setLinePrice(e.target.value)} size="small" sx={{ width: 120 }} />
                    <TextField label="Description" value={lineDesc} onChange={(e) => setLineDesc(e.target.value)} size="small" sx={{ flex: 2, minWidth: 120 }} />
                    <Button variant="outlined" onClick={() => addLineMut.mutate()} disabled={!lineProduct}>Add line</Button>
                  </Stack>
                  {lineHint && <Typography variant="caption" color="text.secondary">{lineHint}</Typography>}
                </Stack>
              )}
              <Stack alignItems="flex-end" spacing={0.5} sx={{ mt: 2 }}>
                <Typography variant="body2">Subtotal: {formatMoney(inv.subtotal ?? 0)}</Typography>
                {(inv.discount_percent ?? 0) > 0 && (
                  <Typography variant="body2" color="error.main">
                    Discount ({inv.discount_percent}%): −{formatMoney(inv.discount_amount ?? 0)}
                  </Typography>
                )}
                {(inv.vat_percent ?? 0) > 0 && (
                  <Typography variant="body2">VAT ({inv.vat_percent}%): {formatMoney(inv.vat_amount ?? 0)}</Typography>
                )}
                <Typography fontWeight={700} color="success.main">TOTAL: {formatMoney(inv.total ?? 0)}</Typography>
              </Stack>
            </Paper>
          </Stack>
        )}
      </div>
    );
  }

  return (
    <div>
      <PageHeader title="Invoices" />
      {invMsg && (
        <Alert severity={invMsg.type} sx={{ mb: 2 }} onClose={() => setInvMsg(null)}>{invMsg.text}</Alert>
      )}
      {bizHint && <Alert severity="warning" sx={{ mb: 2 }}>{bizHint}</Alert>}

      <Paper variant="outlined" sx={{ p: 2, mb: 3 }}>
        <Typography fontWeight={700} sx={{ mb: 1 }}>New Invoice</Typography>
        <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1 }}>Bill To</Typography>
        <Stack spacing={2}>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
            <TextField label="Customer Name" value={customer} onChange={(e) => setCustomer(e.target.value)} required fullWidth />
            <TextField label="Email" value={createEmail} onChange={(e) => setCreateEmail(e.target.value)} fullWidth />
          </Stack>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
            <TextField label="Address" value={createAddress} onChange={(e) => setCreateAddress(e.target.value)} fullWidth />
            <TextField
              label="Due Date"
              type="date"
              value={createDue}
              onChange={(e) => setCreateDue(e.target.value)}
              InputLabelProps={{ shrink: true }}
              fullWidth
            />
          </Stack>
          <Typography variant="caption" color="text.secondary">
            Leave blank to auto-apply workspace policy (+{dueDays} days).
          </Typography>

          <Divider />
          <Stack direction="row" spacing={1} alignItems="baseline" flexWrap="wrap">
            <Typography fontWeight={600}>Line Items</Typography>
            <Typography variant="caption" color="text.secondary">Type a product name, set qty/rate, then Add line</Typography>
          </Stack>

          {draftLines.length > 0 && (
            <DataTable
              columns={[
                { id: "product_name", label: "Product" },
                { id: "quantity", label: "Qty", align: "right" },
                {
                  id: "unit_price",
                  label: "Rate",
                  align: "right",
                  render: (r) => formatMoney(Number((r as DraftLine).unit_price)),
                },
                {
                  id: "line_total",
                  label: "Amount",
                  align: "right",
                  render: (r) => {
                    const row = r as DraftLine;
                    return formatMoney(row.quantity * row.unit_price);
                  },
                },
                {
                  id: "rm",
                  label: "",
                  render: (r) => (
                    <Button
                      size="small"
                      color="error"
                      onClick={() => setDraftLines((prev) => prev.filter((x) => x.id !== (r as DraftLine).id))}
                    >
                      Remove
                    </Button>
                  ),
                },
              ]}
              rows={draftLines as unknown as Record<string, unknown>[]}
              emptyMessage=""
            />
          )}

          <Box sx={{ p: 1.5, bgcolor: "action.hover", borderRadius: 1, border: 1, borderColor: "divider" }}>
            <Stack spacing={1}>
              <Autocomplete
                options={products}
                getOptionLabel={(p) => `${p.name} — ${formatMoney(p.price)}`}
                filterOptions={(opts, { inputValue }) => {
                  const q = inputValue.trim().toLowerCase();
                  if (!q) return opts;
                  return opts.filter((p) => p.name.toLowerCase().includes(q));
                }}
                value={formSelected}
                onChange={(_e, value) => onPickFormProduct(value ? String(value.id) : "")}
                isOptionEqualToValue={(a, b) => a.id === b.id}
                size="small"
                renderInput={(params) => (
                  <TextField {...params} label="Product" placeholder="Type to search by name…" fullWidth />
                )}
              />
              {formLineHint && <Typography variant="caption" color="text.secondary">{formLineHint}</Typography>}
              <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                <TextField label="Qty" type="number" size="small" value={formQty} onChange={(e) => setFormQty(e.target.value)} sx={{ width: 90 }} />
                <TextField label="Rate" type="number" size="small" value={formPrice} onChange={(e) => setFormPrice(e.target.value)} sx={{ width: 120 }} />
                <TextField label="Description" size="small" value={formDesc} onChange={(e) => setFormDesc(e.target.value)} sx={{ flex: 1, minWidth: 140 }} />
                <Button variant="contained" color="success" startIcon={<AddIcon />} onClick={addDraftLine}>Add line</Button>
              </Stack>
              {formErr && <Typography variant="body2" color="error">{formErr}</Typography>}
            </Stack>
          </Box>

          <Paper variant="outlined" sx={{ p: 1.5, alignSelf: "flex-end", minWidth: 240 }}>
            <Stack alignItems="flex-end" spacing={0.5}>
              <Typography variant="body2">Subtotal: {formatMoney(createPreview.subtotal)}</Typography>
              {Number(createDiscountPct) > 0 && (
                <Typography variant="body2" color="error.main">
                  Discount ({createDiscountPct}%): −{formatMoney(createPreview.discountAmount)}
                </Typography>
              )}
              {createVat && Number(createVatPct) > 0 && (
                <Typography variant="body2">
                  VAT ({createVatPct}%): {formatMoney(createPreview.vatAmount)}
                </Typography>
              )}
              <Typography fontWeight={700} color="success.main">Total: {formatMoney(createPreview.total)}</Typography>
            </Stack>
          </Paper>

          <Divider />
          <Typography fontWeight={600}>Tax & terms</Typography>
          <FormControlLabel
            control={<Switch checked={createVat} onChange={(e) => setCreateVat(e.target.checked)} />}
            label="Include VAT"
          />
          <FormControlLabel
            control={
              <Switch
                checked={createAffectsBusiness}
                onChange={(e) => setCreateAffectsBusiness(e.target.checked)}
              />
            }
            label="Affect business metrics"
          />
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: -0.5, mb: 0.5 }}>
            When on, confirming this invoice updates revenue, profit, stock, and accounts. When off, it is a document-only invoice (PDF/quote).
          </Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
            {createVat && (
              <TextField label="VAT %" type="number" value={createVatPct} onChange={(e) => setCreateVatPct(e.target.value)} sx={{ width: 140 }} />
            )}
            <TextField label="Discount %" type="number" value={createDiscountPct} onChange={(e) => setCreateDiscountPct(e.target.value)} sx={{ width: 140 }} />
          </Stack>
          <TextField
            label="Notes"
            placeholder="Payment details, bank account, terms (also shown on PDF)..."
            value={createNotes}
            onChange={(e) => setCreateNotes(e.target.value)}
            fullWidth
            multiline
            minRows={2}
          />
          <Stack direction="row" spacing={2} alignItems="center">
            <Button
              variant="contained"
              color="error"
              onClick={() => createMut.mutate()}
              disabled={createMut.isPending || !customer.trim()}
            >
              Save Invoice
            </Button>
            {createMut.isPending && <Typography variant="body2" color="text.secondary">Saving…</Typography>}
          </Stack>
        </Stack>
      </Paper>

      <Typography fontWeight={700} sx={{ mb: 1 }}>All Invoices</Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} sx={{ mb: 2 }} alignItems={{ sm: "center" }}>
        <TextField
          label="Search"
          size="small"
          value={listSearchInput}
          onChange={(e) => setListSearchInput(e.target.value)}
          placeholder="Invoice # or customer name"
          sx={{ minWidth: 260, flex: 1 }}
        />
        <TextField
          select
          label="Status"
          size="small"
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(0); }}
          sx={{ minWidth: 160 }}
        >
          <MenuItem value="all">All statuses</MenuItem>
          <MenuItem value="draft">Draft</MenuItem>
          <MenuItem value="confirmed">Confirmed</MenuItem>
          <MenuItem value="partially paid">Partially Paid</MenuItem>
          <MenuItem value="paid">Paid</MenuItem>
          <MenuItem value="cancelled">Cancelled</MenuItem>
        </TextField>
        {(listSearch || statusFilter !== "all") && (
          <Button
            size="small"
            onClick={() => {
              setListSearchInput("");
              setListSearch("");
              setStatusFilter("all");
              setPage(0);
            }}
          >
            Clear
          </Button>
        )}
      </Stack>
      <DataTable<Invoice>
        columns={[
          {
            id: "invoice_number",
            label: "Invoice #",
            render: (r) => (
              <Typography color="error.main" fontWeight={600} variant="body2">
                {r.invoice_number}
              </Typography>
            ),
          },
          { id: "customer_name", label: "Customer" },
          {
            id: "due_date",
            label: "Due",
            render: (r) => (r.due_date ? formatDate(r.due_date) : "—"),
          },
          {
            id: "status",
            label: "Status",
            render: (r) => (
              <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap>
                <Chip
                  size="small"
                  label={r.status}
                  color={statusColor[normStatus(r.status)] ?? "default"}
                />
                {r.affects_business === false && (
                  <Chip size="small" label="Doc only" variant="outlined" color="warning" />
                )}
              </Stack>
            ),
          },
          {
            id: "total",
            label: "Total",
            align: "right",
            render: (r) => formatMoney(r.total ?? 0),
          },
          {
            id: "actions",
            label: "",
            align: "right",
            render: (r) => (
              <Stack direction="row" spacing={0.5} justifyContent="flex-end">
                <IconButton
                  size="small"
                  title="Download PDF"
                  onClick={() => listPdfMut.mutate(r.id)}
                >
                  <PictureAsPdfIcon fontSize="small" />
                </IconButton>
                <IconButton
                  size="small"
                  title="Open"
                  onClick={() => openDetail(r.id)}
                >
                  <OpenInNewIcon fontSize="small" />
                </IconButton>
              </Stack>
            ),
          },
        ]}
        rows={data?.items ?? []}
        loading={isLoading}
        error={error ? apiErrorMessage(error) : null}
        page={page}
        pageSize={pageSize}
        total={data?.total ?? 0}
        onPageChange={setPage}
        onPageSizeChange={(s) => { setPageSize(s); setPage(0); }}
        emptyMessage="No invoices yet"
        groupBy={{
          getKey: (r) => normStatus(r.status) || "unknown",
          order: STATUS_GROUP_ORDER,
        }}
      />
    </div>
  );
}
