import { useEffect, useState } from "react";
import {
  Alert, Autocomplete, Box, Button, Chip, Divider, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import KeyboardArrowDownIcon from "@mui/icons-material/KeyboardArrowDown";
import KeyboardArrowUpIcon from "@mui/icons-material/KeyboardArrowUp";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import {
  createProduct, createStockRequest, deleteProduct,
  dispatchTransfer, fetchOutgoingTransfers, fetchProducts,
  fetchTransferCapabilities, fetchTransferHistory, fetchTransferReports, Product,
  generateTransferToken, receiveTransfer, TransferRequest, updateProduct, updateProductPricing, updateStock,
  validateTransferToken, validateReceiveToken,
} from "@/services/inventory";
import { apiErrorMessage, formatDate, formatMoney } from "@/utils/format";
import { invalidateAfterInventory } from "@/utils/queryInvalidation";

const xferCols = [
  {
    id: "token",
    label: "Token",
    render: (r: Record<string, unknown>) => {
      const t = String(r.token ?? "");
      return t ? t.replace(/^TRF-([A-Z0-9]{4})-([A-Z0-9]{4})$/, "TRF-••••-••••") : "—";
    }
  },
  { id: "status", label: "Status", render: (r: Record<string, unknown>) => <Chip size="small" label={String(r.status ?? "")} /> },
  { id: "summary", label: "Items" },
  { id: "notes", label: "Notes" },
  { id: "created_at", label: "Created", render: (r: Record<string, unknown>) => formatDate(r.created_at as string) },
];

export default function InventoryPage() {
  const qc = useQueryClient();
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [stockDlg, setStockDlg] = useState<{ id: number; stock: number } | null>(null);
  /** Draft sell/cost prices keyed by product id — saved only when user clicks Save. */
  const [priceDrafts, setPriceDrafts] = useState<Record<number, { price: string; cost_price: string }>>({});
  const [form, setForm] = useState({ name: "", price: 0, cost_price: 0, stock: 0, min_stock: 5 });
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");

  // Debounce typing so we don't hit the API on every keystroke
  useEffect(() => {
    const t = setTimeout(() => {
      const q = searchInput.trim();
      setSearch(q);
      setPage(0);
      if (q) setCollapsedSections((prev) => (prev.products ? { ...prev, products: false } : prev));
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);
  const [collapsedSections, setCollapsedSections] = useState<Record<string, boolean>>({
    outgoing: false,
    transfers: false,
    legacyTransfers: false,
    products: false,
  });

  const toggleSection = (secId: string) => {
    setCollapsedSections((prev) => ({ ...prev, [secId]: !prev[secId] }));
  };

  // Receiver: request stock
  const [reqForm, setReqForm] = useState({ product_id: "", quantity: "1", notes: "", branch: "" });
  const [customProductName, setCustomProductName] = useState("");
  const [activeRequest, setActiveRequest] = useState<TransferRequest | null>(null);

  // Sender: transfer by token
  const [tokenInput, setTokenInput] = useState("");
  const [tokenPreview, setTokenPreview] = useState<TransferRequest | null>(null);
  const [dispatchLines, setDispatchLines] = useState<Record<number, { qty: string; product_id: string }>>({});

  // Receiver: accept shipment by token
  const [receiveTokenInput, setReceiveTokenInput] = useState("");
  const [receiveTokenPreview, setReceiveTokenPreview] = useState<TransferRequest | null>(null);

  const { data, isLoading, error: loadError } = useQuery({
    queryKey: ["inventory", "products", page + 1, pageSize, search],
    queryFn: () => fetchProducts(page + 1, pageSize, search),
  });
  // Full catalog for type-to-search (same pattern as Sales Product field)
  const catalogQ = useQuery({
    queryKey: ["inventory", "products", "catalog-search"],
    queryFn: () => fetchProducts(1, 200),
  });
  const catalog = catalogQ.data?.items ?? [];
  const outgoingQ = useQuery({ queryKey: ["inventory", "transfers", "out"], queryFn: fetchOutgoingTransfers });
  const historyQ = useQuery({ queryKey: ["inventory", "transfers", "history"], queryFn: () => fetchTransferHistory() });
  const reportsQ = useQuery({ queryKey: ["inventory", "transfers", "reports"], queryFn: () => fetchTransferReports("all", 50) });
  const capQ = useQuery({ queryKey: ["inventory", "transfers", "capabilities"], queryFn: fetchTransferCapabilities });

  const caps = capQ.data ?? {};
  const showXfer = caps.can_request_stock || caps.can_transfer_inventory || caps.can_receive_transfers || caps.can_view_reports;

  const xferProductsQ = useQuery({
    queryKey: ["inventory", "products", "transfer-picker"],
    queryFn: () => fetchProducts(1, 200),
    enabled: showXfer,
  });

  const invalidateAll = () => { invalidateAfterInventory(qc); };
  const invalidateXfer = () => {
    qc.invalidateQueries({ queryKey: ["inventory", "transfers"] });
    invalidateAfterInventory(qc);
  };

  const clearForm = () => {
    setEditingId(null);
    setForm({ name: "", price: 0, cost_price: 0, stock: 0, min_stock: 5 });
    setError("");
    setSuccess("");
  };

  const saveMut = useMutation({
    mutationFn: () => editingId ? updateProduct(editingId, form) : createProduct(form),
    onSuccess: () => { invalidateAll(); setSuccess(editingId ? "Product updated." : "Product added."); clearForm(); },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const deleteMut = useMutation({
    mutationFn: deleteProduct,
    onSuccess: () => { invalidateAll(); setSuccess("Product deleted."); },
  });

  const stockMut = useMutation({
    mutationFn: () => updateStock(stockDlg!.id, stockDlg!.stock),
    onSuccess: () => { invalidateAll(); setStockDlg(null); setSuccess("Stock updated."); },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const priceMut = useMutation({
    mutationFn: (payload: { id: number; price: number; cost_price: number }) =>
      updateProductPricing(payload.id, { price: payload.price, cost_price: payload.cost_price }),
    onSuccess: (_data, vars) => {
      invalidateAll();
      setPriceDrafts((prev) => {
        const next = { ...prev };
        delete next[vars.id];
        return next;
      });
      setSuccess("Price saved.");
      setError("");
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const draftFor = (r: Product) => {
    const id = r.id!;
    const d = priceDrafts[id];
    return {
      price: d?.price ?? String(r.price ?? 0),
      cost_price: d?.cost_price ?? String(r.cost_price ?? 0),
    };
  };

  const setDraftField = (r: Product, field: "price" | "cost_price", value: string) => {
    if (!r.id) return;
    const cur = draftFor(r);
    setPriceDrafts((prev) => ({
      ...prev,
      [r.id!]: { ...cur, [field]: value },
    }));
  };

  const isPriceDirty = (r: Product) => {
    const d = draftFor(r);
    return Number(d.price) !== Number(r.price) || Number(d.cost_price) !== Number(r.cost_price ?? 0);
  };

  const saveRowPrice = (r: Product) => {
    if (!r.id) return;
    const d = draftFor(r);
    const price = Number(d.price);
    const cost_price = Number(d.cost_price);
    if (Number.isNaN(price) || Number.isNaN(cost_price) || price < 0 || cost_price < 0) {
      setError("Price and cost must be valid numbers ≥ 0.");
      return;
    }
    if (!isPriceDirty(r)) {
      setSuccess("No price changes to save.");
      return;
    }
    priceMut.mutate({ id: r.id, price, cost_price });
  };
  const createReqMut = useMutation({
    mutationFn: () => {
      const line = reqForm.product_id === "custom_item"
        ? { product_name: customProductName.trim(), quantity: Number(reqForm.quantity) }
        : { product_id: Number(reqForm.product_id), quantity: Number(reqForm.quantity) };
      return createStockRequest({
        lines: [line],
        notes: reqForm.notes,
        branch: reqForm.branch,
      });
    },
    onSuccess: (res) => {
      setActiveRequest(res);
      setSuccess("Stock request created. Generate a transfer token to share with your supplier.");
      setCustomProductName("");
      invalidateXfer();
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const tokenMut = useMutation({
    mutationFn: () => generateTransferToken(activeRequest!.id),
    onSuccess: (res) => {
      setActiveRequest(res);
      setSuccess(`Transfer token generated: ${res.token}`);
      invalidateXfer();
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const validateMut = useMutation({
    mutationFn: () => validateTransferToken(tokenInput.trim()),
    onSuccess: (res) => {
      setTokenPreview(res);
      const lines: Record<number, { qty: string; product_id: string }> = {};
      (res.items || []).forEach((it) => {
        const remaining = it.requested_quantity - it.dispatched_quantity;
        lines[it.id] = { qty: String(remaining), product_id: "" };
      });
      setDispatchLines(lines);
      setSuccess("Token validated.");
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const dispatchMut = useMutation({
    mutationFn: () => {
      const lines = Object.entries(dispatchLines)
        .filter(([, v]) => Number(v.qty) > 0 && v.product_id)
        .map(([itemId, v]) => ({
          item_id: Number(itemId),
          quantity: Number(v.qty),
          from_product_id: Number(v.product_id),
        }));
      return dispatchTransfer(tokenPreview!.id, { lines });
    },
    onSuccess: () => {
      setTokenPreview(null);
      setTokenInput("");
      setSuccess("Transfer dispatched. Stock has left your inventory.");
      invalidateXfer();
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const validateReceiveMut = useMutation({
    mutationFn: () => validateReceiveToken(receiveTokenInput.trim()),
    onSuccess: (res) => {
      setReceiveTokenPreview(res);
      setSuccess("Receive token validated successfully.");
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const receiveMut = useMutation({
    mutationFn: (id: number) => receiveTransfer(id, { action: "accept" }),
    onSuccess: () => {
      invalidateXfer();
      setSuccess("Shipment received into inventory.");
      setReceiveTokenPreview(null);
      setReceiveTokenInput("");
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const rejectMut = useMutation({
    mutationFn: (id: number) => receiveTransfer(id, { action: "reject" }),
    onSuccess: () => {
      invalidateXfer();
      setSuccess("Shipment rejected.");
      setReceiveTokenPreview(null);
      setReceiveTokenInput("");
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });



  const startEdit = (p: Product) => {
    setEditingId(p.id ?? null);
    setForm({ name: p.name, price: p.price, cost_price: p.cost_price ?? 0, stock: p.stock, min_stock: p.min_stock ?? 5 });
    setSuccess(`Editing: ${p.name}`);
    setError("");
  };

  const outgoingRows = (outgoingQ.data as TransferRequest[]) ?? [];
  const historyData = historyQ.data;
  const reportRows = (reportsQ.data as TransferRequest[]) ?? [];
  const legacyHistory = historyData?.legacy ?? [];
  const tokenHistory = historyData?.token_transfers ?? [];

  return (
    <div>
      <PageHeader title="Inventory" />

      <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>Add / Edit Product</Typography>
      <Divider sx={{ mb: 2 }} />
      <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 3 }}>
        <Stack spacing={2}>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2} flexWrap="wrap">
            <TextField
              label="Name"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              sx={{ minWidth: 200, flex: 1, width: { xs: "100%", sm: "auto" } }}
            />
            <TextField
              label="Sell Price"
              type="number"
              value={form.price}
              onChange={(e) => setForm({ ...form, price: +e.target.value })}
              sx={{ width: { xs: "100%", sm: 140 } }}
            />
            <TextField
              label="Cost Price"
              type="number"
              value={form.cost_price}
              onChange={(e) => setForm({ ...form, cost_price: +e.target.value })}
              sx={{ width: { xs: "100%", sm: 140 } }}
            />
          </Stack>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2} flexWrap="wrap">
            <TextField
              label="Stock"
              type="number"
              value={form.stock}
              onChange={(e) => setForm({ ...form, stock: +e.target.value })}
              sx={{ width: { xs: "100%", sm: 140 } }}
            />
            <TextField
              label="Min Stock"
              type="number"
              value={form.min_stock}
              onChange={(e) => setForm({ ...form, min_stock: +e.target.value })}
              sx={{ width: { xs: "100%", sm: 140 } }}
            />
          </Stack>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1} alignItems={{ xs: "stretch", sm: "center" }} flexWrap="wrap">
            <Button
              variant="contained"
              color="success"
              onClick={() => saveMut.mutate()}
              disabled={saveMut.isPending}
              sx={{ width: { xs: "100%", sm: "auto" } }}
            >
              Save
            </Button>
            <Button
              variant="outlined"
              onClick={clearForm}
              sx={{ width: { xs: "100%", sm: "auto" } }}
            >
              Cancel
            </Button>
            {error && <Alert severity="error" sx={{ py: 0 }}>{error}</Alert>}
            {success && <Alert severity="success" sx={{ py: 0 }}>{success}</Alert>}
          </Stack>
        </Stack>
      </Box>

      {showXfer && (
        <>
          <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>Cross-workspace inventory transfer</Typography>
          <Divider sx={{ mb: 2 }} />
          <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 3 }}>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              Transfers use secure tokens. The receiving business generates a token; the sending business enters it. No business browsing.
            </Typography>
            <Stack spacing={3}>
              {caps.can_request_stock && (
                <Box>
                  <Typography variant="subtitle2" sx={{ mb: 1 }}>Request Stock (receiving business)</Typography>
                  <Stack direction="row" spacing={2} flexWrap="wrap">
                    <TextField select label="Requested product" value={reqForm.product_id} onChange={(e) => setReqForm({ ...reqForm, product_id: e.target.value })} sx={{ minWidth: 200, flex: 1 }}>
                      <MenuItem value="custom_item"><em>Other / Custom Product...</em></MenuItem>
                      {(xferProductsQ.data?.items ?? []).map((p) => (
                        <MenuItem key={p.id} value={String(p.id)}>{p.name}</MenuItem>
                      ))}
                    </TextField>
                    {reqForm.product_id === "custom_item" && (
                      <TextField
                        label="Product Name"
                        value={customProductName}
                        onChange={(e) => setCustomProductName(e.target.value)}
                        sx={{ minWidth: 200, flex: 1 }}
                        required
                      />
                    )}
                    <TextField label="Quantity" type="number" value={reqForm.quantity} onChange={(e) => setReqForm({ ...reqForm, quantity: e.target.value })} sx={{ width: 120 }} />
                    <TextField label="Branch" value={reqForm.branch} onChange={(e) => setReqForm({ ...reqForm, branch: e.target.value })} sx={{ width: 140 }} />
                    <TextField label="Notes" value={reqForm.notes} onChange={(e) => setReqForm({ ...reqForm, notes: e.target.value })} sx={{ minWidth: 200, flex: 1 }} />
                    <Button
                      variant="contained"
                      onClick={() => createReqMut.mutate()}
                      disabled={
                        !reqForm.product_id ||
                        (reqForm.product_id === "custom_item" && !customProductName.trim())
                      }
                    >
                      Add request
                    </Button>
                    {activeRequest && (
                      <Button variant="outlined" onClick={() => tokenMut.mutate()} disabled={tokenMut.isPending}>
                        Generate transfer token
                      </Button>
                    )}
                  </Stack>
                  {activeRequest?.token && (
                    <Box sx={{ mt: 2, p: 2, bgcolor: "action.hover", borderRadius: 1 }}>
                      <Typography variant="h6" fontFamily="monospace">{activeRequest.token}</Typography>
                      <Typography variant="caption" color="text.secondary">
                        Expires: {activeRequest.expires_at ? formatDate(activeRequest.expires_at) : "—"}
                      </Typography>
                      {activeRequest.qr_url && (
                        <Box sx={{ mt: 1 }}>
                          <img src={activeRequest.qr_url} alt="Transfer token QR" width={160} height={160} />
                        </Box>
                      )}
                    </Box>
                  )}
                </Box>
              )}

              {caps.can_transfer_inventory && (
                <Box>
                  <Typography variant="subtitle2" sx={{ mb: 1 }}>Transfer Inventory (sending business)</Typography>
                  <Stack direction="row" spacing={2} flexWrap="wrap" alignItems="center">
                    <TextField label="Enter transfer token" value={tokenInput} onChange={(e) => setTokenInput(e.target.value.toUpperCase())} placeholder="TRF-7KX9-PQ42" sx={{ minWidth: 220 }} />
                    <Button variant="contained" onClick={() => validateMut.mutate()} disabled={!tokenInput.trim()}>Validate token</Button>
                  </Stack>
                  {tokenPreview && (
                    <Box sx={{ mt: 2, p: 2, border: 1, borderColor: "divider", borderRadius: 1 }}>
                      <Typography variant="body2"><strong>Receiving:</strong> {tokenPreview.receiving_business_name || tokenPreview.requesting_name}</Typography>
                      <Typography variant="body2"><strong>Branch:</strong> {tokenPreview.branch || "—"}</Typography>
                      <Typography variant="body2" sx={{ mb: 1 }}><strong>Notes:</strong> {tokenPreview.notes || "—"}</Typography>
                      {(tokenPreview.items || []).map((it) => (
                        <Stack key={it.id} direction="row" spacing={1} sx={{ mb: 1 }} flexWrap="wrap">
                          <Typography variant="body2" sx={{ minWidth: 120 }}>{it.product_name} (need {it.requested_quantity - it.dispatched_quantity})</Typography>
                          <TextField select label="Your product" size="small" value={dispatchLines[it.id]?.product_id || ""} onChange={(e) => setDispatchLines({ ...dispatchLines, [it.id]: { ...dispatchLines[it.id], product_id: e.target.value } })} sx={{ minWidth: 160 }}>
                            {(xferProductsQ.data?.items ?? []).map((p) => (
                              <MenuItem key={p.id} value={String(p.id)}>{p.name} (stock: {p.stock})</MenuItem>
                            ))}
                          </TextField>
                          <TextField label="Dispatch qty" size="small" type="number" value={dispatchLines[it.id]?.qty || ""} onChange={(e) => setDispatchLines({ ...dispatchLines, [it.id]: { ...dispatchLines[it.id], qty: e.target.value } })} sx={{ width: 100 }} />
                        </Stack>
                      ))}
                      <Button variant="contained" color="success" onClick={() => dispatchMut.mutate()} disabled={dispatchMut.isPending}>Dispatch shipment</Button>
                    </Box>
                  )}
                </Box>
              )}

              {caps.can_receive_transfers && (
                <Box>
                  <Typography variant="subtitle2" sx={{ mb: 1 }}>Receive Shipment (receiving business)</Typography>
                  <Stack direction="row" spacing={2} flexWrap="wrap" alignItems="center">
                    <TextField
                      label="Enter transfer token to receive"
                      value={receiveTokenInput}
                      onChange={(e) => setReceiveTokenInput(e.target.value.toUpperCase())}
                      placeholder="TRF-LZW7-XZTR"
                      sx={{ minWidth: 220 }}
                    />
                    <Button
                      variant="contained"
                      onClick={() => validateReceiveMut.mutate()}
                      disabled={!receiveTokenInput.trim()}
                    >
                      Validate token
                    </Button>
                  </Stack>
                  {receiveTokenPreview && (
                    <Box sx={{ mt: 2, p: 2, border: 1, borderColor: "divider", borderRadius: 1 }}>
                      <Typography variant="body2"><strong>Supplier:</strong> {receiveTokenPreview.supplying_business_name || receiveTokenPreview.supplying_name || "—"}</Typography>
                      <Typography variant="body2"><strong>Status:</strong> {receiveTokenPreview.status}</Typography>
                      <Typography variant="body2" sx={{ mb: 1 }}><strong>Items:</strong> {receiveTokenPreview.summary}</Typography>
                      <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
                        {["dispatched", "partially_fulfilled", "partially_received"].includes(receiveTokenPreview.status) && (
                          <>
                            <Button variant="contained" color="success" onClick={() => receiveMut.mutate(receiveTokenPreview.id)}>Accept Shipment</Button>
                            <Button variant="outlined" color="error" onClick={() => rejectMut.mutate(receiveTokenPreview.id)}>Reject Shipment</Button>
                          </>
                        )}
                      </Stack>
                    </Box>
                  )}
                </Box>
              )}

              {caps.can_transfer_inventory && (
                <>
                  <Stack direction="row" alignItems="center" spacing={1} sx={{ cursor: "pointer", mb: 1, userSelect: "none" }} onClick={() => toggleSection("outgoing")}>
                    {collapsedSections.outgoing ? <KeyboardArrowDownIcon fontSize="small" sx={{ color: "text.secondary" }} /> : <KeyboardArrowUpIcon fontSize="small" sx={{ color: "text.secondary" }} />}
                    <Typography variant="subtitle2" fontWeight={700}>Outgoing dispatches</Typography>
                  </Stack>
                  {!collapsedSections.outgoing && (
                    <Stack spacing={1} sx={{ mb: 2 }}>
                      {outgoingRows.length ? outgoingRows.map((r) => (
                        <Box key={r.id} sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 1 }}>
                          <Chip size="small" label={r.status} sx={{ mr: 1 }} />
                          <Typography variant="body2" component="span">
                            {r.token ? r.token.replace(/^TRF-([A-Z0-9]{4})-([A-Z0-9]{4})$/, "TRF-••••-••••") : "—"} → {r.requesting_name}: {r.summary}
                          </Typography>
                        </Box>
                      )) : <Typography variant="body2" color="text.secondary">No outgoing dispatches.</Typography>}
                    </Stack>
                  )}
                </>
              )}

              {caps.can_view_reports && (
                <>
                  <Stack direction="row" alignItems="center" spacing={1} sx={{ cursor: "pointer", mb: 1, userSelect: "none" }} onClick={() => toggleSection("transfers")}>
                    {collapsedSections.transfers ? <KeyboardArrowDownIcon fontSize="small" sx={{ color: "text.secondary" }} /> : <KeyboardArrowUpIcon fontSize="small" sx={{ color: "text.secondary" }} />}
                    <Typography variant="subtitle2" fontWeight={700}>Transfer reports</Typography>
                  </Stack>
                  {!collapsedSections.transfers && (
                    <Box sx={{ mb: 2 }}>
                      <DataTable columns={xferCols} rows={reportRows as unknown as Record<string, unknown>[]} loading={reportsQ.isLoading} />
                    </Box>
                  )}

                  {legacyHistory.length > 0 && (
                    <>
                      <Stack direction="row" alignItems="center" spacing={1} sx={{ cursor: "pointer", mt: 2, mb: 1, userSelect: "none" }} onClick={() => toggleSection("legacyTransfers")}>
                        {collapsedSections.legacyTransfers ? <KeyboardArrowDownIcon fontSize="small" sx={{ color: "text.secondary" }} /> : <KeyboardArrowUpIcon fontSize="small" sx={{ color: "text.secondary" }} />}
                        <Typography variant="subtitle2" fontWeight={700}>Historical transfers (legacy)</Typography>
                      </Stack>
                      {!collapsedSections.legacyTransfers && (
                        <Box sx={{ mb: 2 }}>
                          <DataTable
                            columns={[
                              { id: "from_name", label: "From" },
                              { id: "to_name", label: "To" },
                              { id: "summary", label: "Items" },
                              { id: "status", label: "Status" },
                              { id: "created_at", label: "Created", render: (r: Record<string, unknown>) => formatDate(r.created_at as string) },
                            ]}
                            rows={legacyHistory}
                          />
                        </Box>
                      )}
                    </>
                  )}

                  {tokenHistory.length > 0 && !collapsedSections.transfers && (
                    <Box sx={{ mt: 2 }}>
                      <DataTable columns={xferCols} rows={tokenHistory as unknown as Record<string, unknown>[]} />
                    </Box>
                  )}
                </>
              )}
            </Stack>
          </Box>
        </>
      )}

      <Stack direction="row" alignItems="center" spacing={1} sx={{ mb: 1, mt: 2 }} flexWrap="wrap">
        <Stack direction="row" alignItems="center" spacing={1} sx={{ cursor: "pointer", userSelect: "none", flex: 1, minWidth: 180 }} onClick={() => toggleSection("products")}>
          {collapsedSections.products ? <KeyboardArrowDownIcon sx={{ color: "text.secondary" }} /> : <KeyboardArrowUpIcon sx={{ color: "text.secondary" }} />}
          <Typography variant="subtitle1" fontWeight={700}>All Products</Typography>
        </Stack>
      </Stack>
      <Divider sx={{ mb: 2 }} />
      {(error || success) && (
        <Box sx={{ mb: 1.5 }}>
          {error && <Alert severity="error" onClose={() => setError("")} sx={{ mb: 1 }}>{error}</Alert>}
          {success && <Alert severity="success" onClose={() => setSuccess("")}>{success}</Alert>}
        </Box>
      )}
      {!collapsedSections.products && (
        <>
          <Autocomplete
            options={catalog}
            getOptionLabel={(p) => `${p.name} — ${formatMoney(p.price)}`}
            filterOptions={(opts, { inputValue }) => {
              const q = inputValue.trim().toLowerCase();
              if (!q) return opts;
              return opts.filter((p) => p.name.toLowerCase().includes(q));
            }}
            inputValue={searchInput}
            onInputChange={(_e, value, reason) => {
              if (reason === "reset") return;
              setSearchInput(value);
            }}
            onChange={(_e, value) => {
              setSearchInput(value ? value.name : "");
            }}
            isOptionEqualToValue={(a, b) => a.id === b.id}
            renderInput={(params) => (
              <TextField {...params} label="Product" placeholder="Type to search by name…" fullWidth />
            )}
            sx={{ mb: 2, maxWidth: 560 }}
          />
        <DataTable<Product>
          columns={[
            { id: "name", label: "Product" },
            {
              id: "price",
              label: "Sell price",
              align: "right",
              render: (r) => (
                <TextField
                  type="number"
                  size="small"
                  value={draftFor(r).price}
                  disabled={priceMut.isPending}
                  onChange={(e) => setDraftField(r, "price", e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      saveRowPrice(r);
                    }
                  }}
                  inputProps={{ min: 0, step: "0.01" }}
                  sx={{ width: 120 }}
                  InputProps={{ sx: { fontSize: 13 } }}
                />
              ),
            },
            {
              id: "cost_price",
              label: "Cost",
              align: "right",
              render: (r) => (
                <TextField
                  type="number"
                  size="small"
                  value={draftFor(r).cost_price}
                  disabled={priceMut.isPending}
                  onChange={(e) => setDraftField(r, "cost_price", e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      saveRowPrice(r);
                    }
                  }}
                  inputProps={{ min: 0, step: "0.01" }}
                  sx={{ width: 120 }}
                  InputProps={{ sx: { fontSize: 13 } }}
                />
              ),
            },
            { id: "stock", label: "Stock", align: "right", render: (r) => <Chip size="small" label={r.stock} color={r.is_low_stock ? "warning" : "default"} /> },
            { id: "min_stock", label: "Min", align: "right" },
            {
              id: "actions", label: "", align: "right",
              render: (r) => (
                <Stack direction="row" spacing={1} justifyContent="flex-end" alignItems="center">
                  <Button
                    size="small"
                    variant="contained"
                    color="success"
                    disabled={!isPriceDirty(r) || priceMut.isPending}
                    onClick={() => saveRowPrice(r)}
                  >
                    Save price
                  </Button>
                  <Button size="small" onClick={() => startEdit(r)}>Edit</Button>
                  <Button size="small" onClick={() => setStockDlg({ id: r.id!, stock: r.stock })}>Stock</Button>
                  <Button size="small" color="error" onClick={() => r.id && deleteMut.mutate(r.id)}>Delete</Button>
                </Stack>
              ),
            },
          ]}
          rows={data?.items ?? []}
          loading={isLoading}
          error={loadError ? apiErrorMessage(loadError) : null}
          page={page}
          pageSize={pageSize}
          total={data?.total ?? 0}
          onPageChange={setPage}
          onPageSizeChange={(s) => { setPageSize(s); setPage(0); }}
          groupBy={{
            getKey: (r) => (r.is_low_stock || (r.min_stock != null && r.stock <= Number(r.min_stock))) ? "low_stock" : "in_stock",
            getLabel: (k) => (k === "low_stock" ? "Low stock" : "In stock"),
            order: ["low_stock", "in_stock"],
          }}
        />
        </>
      )}

      {stockDlg != null && (
        <Box sx={{ mt: 2, p: 2, border: 1, borderColor: "divider", borderRadius: 2, maxWidth: 360 }}>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>Update stock</Typography>
          <Stack direction="row" spacing={1}>
            <TextField label="Stock quantity" type="number" size="small" value={stockDlg.stock} onChange={(e) => setStockDlg({ ...stockDlg, stock: +e.target.value })} />
            <Button variant="contained" onClick={() => stockMut.mutate()}>Save</Button>
            <Button onClick={() => setStockDlg(null)}>Cancel</Button>
          </Stack>
        </Box>
      )}
    </div>
  );
}
