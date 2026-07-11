import { useState } from "react";
import {
  Alert, Box, Button, Chip, Divider, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import {
  approveTransfer, cancelTransfer, createProduct, deleteProduct,
  fetchIncomingTransfers, fetchOutgoingTransfers, fetchProducts,
  fetchTransferCapabilities, fetchTransferDestinations, fetchTransferHistory, Product,
  rejectTransfer, requestTransfer, updateProduct, updateStock,
} from "@/services/inventory";
import { apiErrorMessage, formatDate, formatMoney } from "@/utils/format";
import { invalidateAfterInventory } from "@/utils/queryInvalidation";

const xferCols = [
  { id: "id", label: "ID" },
  { id: "from_name", label: "From" },
  { id: "to_name", label: "To" },
  { id: "summary", label: "Items" },
  { id: "note", label: "Note" },
  { id: "created_at", label: "Created", render: (r: Record<string, unknown>) => formatDate(r.created_at as string) },
];

export default function InventoryPage() {
  const qc = useQueryClient();
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [stockDlg, setStockDlg] = useState<{ id: number; stock: number } | null>(null);
  const [form, setForm] = useState({ name: "", price: 0, cost_price: 0, stock: 0, min_stock: 5 });
  const [xferForm, setXferForm] = useState({ to_org: "", product_id: "", quantity: "1", note: "" });
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const { data, isLoading, error: loadError } = useQuery({
    queryKey: ["inventory", "products", page + 1, pageSize],
    queryFn: () => fetchProducts(page + 1, pageSize),
  });
  const incomingQ = useQuery({ queryKey: ["inventory", "transfers", "in"], queryFn: fetchIncomingTransfers });
  const outgoingQ = useQuery({ queryKey: ["inventory", "transfers", "out"], queryFn: fetchOutgoingTransfers });
  const historyQ = useQuery({ queryKey: ["inventory", "transfers", "history"], queryFn: () => fetchTransferHistory() });
  const destQ = useQuery({ queryKey: ["inventory", "transfers", "dest"], queryFn: fetchTransferDestinations });
  const capQ = useQuery({ queryKey: ["inventory", "transfers", "capabilities"], queryFn: fetchTransferCapabilities });

  const caps = capQ.data ?? { can_request: false, can_approve: false, can_view_history: false };
  const showXfer = caps.can_request || caps.can_approve || caps.can_view_history;

  // Flet transfer dropdown uses get_all() — load a large page for picker, not only current table page.
  const xferProductsQ = useQuery({
    queryKey: ["inventory", "products", "transfer-picker"],
    queryFn: () => fetchProducts(1, 200),
    enabled: showXfer && caps.can_request,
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
    mutationFn: () => editingId
      ? updateProduct(editingId, form)
      : createProduct(form),
    onSuccess: () => {
      invalidateAll();
      setSuccess(editingId ? "Product updated." : "Product added.");
      clearForm();
    },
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

  const xferMut = useMutation({
    mutationFn: () => requestTransfer({
      to_organization_id: Number(xferForm.to_org),
      lines: [{ product_id: Number(xferForm.product_id), quantity: Number(xferForm.quantity) }],
      note: xferForm.note,
    }),
    onSuccess: () => {
      invalidateXfer();
      setXferForm({ to_org: "", product_id: "", quantity: "1", note: "" });
      setSuccess("Transfer request submitted.");
    },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const approveMut = useMutation({
    mutationFn: approveTransfer,
    onSuccess: () => { invalidateXfer(); setSuccess("Transfer approved."); },
    onError: (e) => setError(apiErrorMessage(e)),
  });
  const rejectMut = useMutation({
    mutationFn: rejectTransfer,
    onSuccess: () => { invalidateXfer(); setSuccess("Transfer rejected."); },
    onError: (e) => setError(apiErrorMessage(e)),
  });
  const cancelMut = useMutation({
    mutationFn: cancelTransfer,
    onSuccess: () => { invalidateXfer(); setSuccess("Transfer cancelled."); },
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const startEdit = (p: Product) => {
    setEditingId(p.id ?? null);
    setForm({
      name: p.name,
      price: p.price,
      cost_price: p.cost_price ?? 0,
      stock: p.stock,
      min_stock: p.min_stock ?? 5,
    });
    setSuccess(`Editing: ${p.name}`);
    setError("");
  };

  const incomingRows = (incomingQ.data as Record<string, unknown>[]) ?? [];
  const outgoingRows = (outgoingQ.data as Record<string, unknown>[]) ?? [];

  return (
    <div>
      <PageHeader title="Inventory" />

      <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>Add / Edit Product</Typography>
      <Divider sx={{ mb: 2 }} />
      <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2, mb: 3 }}>
        <Stack spacing={2}>
          <Stack direction="row" spacing={2} flexWrap="wrap">
            <TextField label="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} sx={{ minWidth: 200, flex: 1 }} />
            <TextField label="Sell Price" type="number" value={form.price} onChange={(e) => setForm({ ...form, price: +e.target.value })} sx={{ width: 140 }} />
            <TextField label="Cost Price" type="number" value={form.cost_price} onChange={(e) => setForm({ ...form, cost_price: +e.target.value })} sx={{ width: 140 }} />
          </Stack>
          <Stack direction="row" spacing={2} flexWrap="wrap">
            <TextField label="Stock" type="number" value={form.stock} onChange={(e) => setForm({ ...form, stock: +e.target.value })} sx={{ width: 140 }} />
            <TextField label="Min Stock" type="number" value={form.min_stock} onChange={(e) => setForm({ ...form, min_stock: +e.target.value })} sx={{ width: 140 }} />
          </Stack>
          <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
            <Button variant="contained" color="success" onClick={() => saveMut.mutate()} disabled={saveMut.isPending}>Save</Button>
            <Button variant="outlined" onClick={clearForm}>Cancel</Button>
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
              Admins and storekeepers can submit transfer requests. Stock moves only after a manager or admin in the destination workspace approves.
            </Typography>
            <Stack spacing={2}>
              {caps.can_request && (
                <Stack direction="row" spacing={2} flexWrap="wrap">
                  <TextField select label="Destination workspace" value={xferForm.to_org} onChange={(e) => setXferForm({ ...xferForm, to_org: e.target.value })} sx={{ minWidth: 200, flex: 1 }}>
                    {(destQ.data ?? []).map((d) => (
                      <MenuItem key={d.id} value={String(d.id)}>{d.name}</MenuItem>
                    ))}
                  </TextField>
                  <TextField select label="Product" value={xferForm.product_id} onChange={(e) => setXferForm({ ...xferForm, product_id: e.target.value })} sx={{ minWidth: 200, flex: 1 }}>
                    {(xferProductsQ.data?.items ?? data?.items ?? []).map((p) => (
                      <MenuItem key={p.id} value={String(p.id)}>{p.name} (stock: {p.stock})</MenuItem>
                    ))}
                  </TextField>
                  <TextField label="Quantity" type="number" value={xferForm.quantity} onChange={(e) => setXferForm({ ...xferForm, quantity: e.target.value })} sx={{ width: 120 }} />
                  <TextField label="Note (optional)" value={xferForm.note} onChange={(e) => setXferForm({ ...xferForm, note: e.target.value })} sx={{ minWidth: 200, flex: 1 }} />
                  <Button variant="contained" onClick={() => xferMut.mutate()} disabled={!xferForm.to_org || !xferForm.product_id}>Submit transfer request</Button>
                </Stack>
              )}

              {caps.can_request && (
                <>
                  <Typography variant="subtitle2">Pending outgoing (awaiting destination approval)</Typography>
                  <Stack spacing={1}>
                    {outgoingRows.length ? outgoingRows.map((r) => (
                      <Box key={String(r.id)} sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 1 }}>
                        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                          <Typography variant="body2">{formatDate(r.created_at as string)} → {String(r.to_name ?? "—")}</Typography>
                          <Button size="small" color="warning" onClick={() => cancelMut.mutate(Number(r.id))}>Cancel request</Button>
                        </Stack>
                        <Typography variant="caption" color="text.secondary">{String(r.summary ?? "—")}</Typography>
                      </Box>
                    )) : <Typography variant="body2" color="text.secondary">No pending outgoing requests.</Typography>}
                  </Stack>
                </>
              )}

              {caps.can_approve && (
                <>
                  <Typography variant="subtitle2">Pending incoming — manager or admin approval</Typography>
                  <Stack spacing={1}>
                    {incomingRows.length ? incomingRows.map((r) => (
                      <Box key={String(r.id)} sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 1 }}>
                        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                          <Typography variant="body2">{formatDate(r.created_at as string)} ← {String(r.from_name ?? "—")}</Typography>
                          <Button size="small" color="success" onClick={() => approveMut.mutate(Number(r.id))}>Approve</Button>
                          <Button size="small" color="error" onClick={() => rejectMut.mutate(Number(r.id))}>Reject</Button>
                        </Stack>
                        <Typography variant="caption" color="text.secondary">{String(r.summary ?? "—")}</Typography>
                      </Box>
                    )) : <Typography variant="body2" color="text.secondary">No pending incoming transfers.</Typography>}
                  </Stack>
                </>
              )}

              {caps.can_view_history && (
                <>
                  <Typography variant="subtitle2">Recent transfers (this workspace)</Typography>
                  <DataTable
                    columns={[
                      ...xferCols,
                      { id: "status", label: "Status", render: (r: Record<string, unknown>) => <Chip size="small" label={String(r.status ?? "")} /> },
                      { id: "direction", label: "Direction" },
                    ]}
                    rows={(historyQ.data as Record<string, unknown>[]) ?? []}
                    loading={historyQ.isLoading}
                  />
                </>
              )}
            </Stack>
          </Box>
        </>
      )}

      <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>All Products</Typography>
      <Divider sx={{ mb: 2 }} />
      <DataTable<Product>
        columns={[
          { id: "name", label: "Product" },
          { id: "price", label: "Price", align: "right", render: (r) => formatMoney(r.price) },
          { id: "cost_price", label: "Cost", align: "right", render: (r) => formatMoney(r.cost_price ?? 0) },
          {
            id: "stock", label: "Stock", align: "right",
            render: (r) => <Chip size="small" label={r.stock} color={r.is_low_stock ? "warning" : "default"} />,
          },
          { id: "min_stock", label: "Min", align: "right" },
          {
            id: "actions", label: "", align: "right",
            render: (r) => (
              <Stack direction="row" spacing={1} justifyContent="flex-end">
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
      />

      {stockDlg != null && (
        <Box sx={{ mt: 2, p: 2, border: 1, borderColor: "divider", borderRadius: 2, maxWidth: 360 }}>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>Update stock</Typography>
          <Stack direction="row" spacing={1}>
            <TextField
              label="Stock quantity"
              type="number"
              size="small"
              value={stockDlg.stock}
              onChange={(e) => setStockDlg({ ...stockDlg, stock: +e.target.value })}
            />
            <Button variant="contained" onClick={() => stockMut.mutate()}>Save</Button>
            <Button onClick={() => setStockDlg(null)}>Cancel</Button>
          </Stack>
        </Box>
      )}
    </div>
  );
}
