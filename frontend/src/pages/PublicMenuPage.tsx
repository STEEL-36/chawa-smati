import { useMemo, useState } from "react";
import { useSearchParams, useParams } from "react-router-dom";
import {
  Alert, Box, Button, Card, CardContent, IconButton, Stack, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import RemoveIcon from "@mui/icons-material/Remove";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchPublicMenu, fetchPublicOrders, placePublicOrder } from "@/services/public";

export default function PublicMenuPage() {
  const { orgId, tableSlug } = useParams();
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const exp = params.get("exp") || "0";
  const qc = useQueryClient();
  const [cart, setCart] = useState<Record<number, { id: number; name: string; price: number; qty: number }>>({});
  const [customer, setCustomer] = useState("");
  const [note, setNote] = useState("");

  const { data, isLoading, error } = useQuery({
    queryKey: ["public-menu", orgId, tableSlug, token, exp],
    enabled: Boolean(orgId && tableSlug),
    queryFn: () => fetchPublicMenu(orgId!, tableSlug!, token, exp),
  });

  const statusQ = useQuery({
    queryKey: ["public-orders", orgId, tableSlug],
    enabled: Boolean(orgId && tableSlug),
    refetchInterval: 15000,
    queryFn: () => fetchPublicOrders(orgId!, tableSlug!, token, exp),
  });

  const orderMut = useMutation({
    mutationFn: () => placePublicOrder(orgId!, tableSlug!, token, exp, {
      customer_name: customer,
      note,
      items: Object.values(cart).map((c) => ({
        item_id: c.id,
        name: c.name,
        quantity: c.qty,
        unit_price: c.price,
      })),
    }),
    onSuccess: () => {
      setCart({});
      setNote("");
      qc.invalidateQueries({ queryKey: ["public-orders"] });
    },
  });

  const total = useMemo(
    () => Object.values(cart).reduce((s, c) => s + c.price * c.qty, 0),
    [cart],
  );

  if (isLoading) return <Box p={4}>Loading menu…</Box>;
  if (error) return <Box p={4}><Alert severity="error">Invalid or expired table link.</Alert></Box>;

  const brand = data?.branding?.brand_name || "Restaurant";
  const accent = data?.branding?.accent_color || "#2C3E9A";
  const logoUrl = String(data?.branding?.logo_url || "").trim();
  const tagline = String(data?.branding?.tagline || "").trim();
  const contact = String(data?.branding?.contact || "").trim();
  const footer = String(data?.branding?.footer_text || "").trim();

  const addItem = (item: { id?: number; name?: string; price?: number }) => {
    const id = Number(item.id || Date.now());
    setCart((prev) => {
      const cur = prev[id];
      return { ...prev, [id]: { id, name: String(item.name || "Item"), price: Number(item.price || 0), qty: (cur?.qty || 0) + 1 } };
    });
  };

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "#f8fafc", py: 4, px: 2 }}>
      <Box maxWidth={520} mx="auto">
        <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 0.5 }}>
          {logoUrl ? (
            <Box
              component="img"
              src={logoUrl}
              alt={brand}
              sx={{ width: 84, height: 84, objectFit: "contain", borderRadius: 2, bgcolor: "#fff", border: "1px solid #e2e8f0" }}
            />
          ) : null}
          <Box>
            <Typography variant="h5" fontWeight={700} sx={{ color: accent }}>{brand}</Typography>
            {tagline ? (
              <Typography variant="body2" color="text.secondary">{tagline}</Typography>
            ) : null}
            <Typography variant="body2" color="text.secondary">
              {data?.table_name || data?.table_slug}
            </Typography>
          </Box>
        </Stack>
        <Box sx={{ mb: 3 }} />

        <Stack spacing={2} sx={{ mb: 3 }}>
          {(data?.menu ?? []).map((item, i) => {
            const id = Number(item.id || i);
            const inCart = cart[id]?.qty || 0;
            return (
              <Card key={id} variant="outlined">
                <CardContent sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", py: "12px !important" }}>
                  <Box>
                    <Typography fontWeight={600}>{String(item.name ?? "Item")}</Typography>
                    <Typography variant="body2" color="primary">TZS {Number(item.price || 0).toLocaleString()}</Typography>
                  </Box>
                  <Stack direction="row" alignItems="center" spacing={1}>
                    {inCart > 0 && (
                      <>
                        <IconButton size="small" onClick={() => setCart((p) => {
                          const n = { ...p };
                          if (n[id].qty <= 1) delete n[id]; else n[id] = { ...n[id], qty: n[id].qty - 1 };
                          return n;
                        })}><RemoveIcon fontSize="small" /></IconButton>
                        <Typography>{inCart}</Typography>
                      </>
                    )}
                    <IconButton color="primary" onClick={() => addItem(item)}><AddIcon /></IconButton>
                  </Stack>
                </CardContent>
              </Card>
            );
          })}
        </Stack>

        {Object.keys(cart).length > 0 && (
          <Card sx={{ mb: 3 }}>
            <CardContent>
              <Typography fontWeight={700} sx={{ mb: 1 }}>Your order — TZS {total.toLocaleString()}</Typography>
              <Stack spacing={1} sx={{ mb: 2 }}>
                <TextField size="small" label="Your name (optional)" value={customer} onChange={(e) => setCustomer(e.target.value)} fullWidth />
                <TextField size="small" label="Notes" value={note} onChange={(e) => setNote(e.target.value)} fullWidth multiline rows={2} />
              </Stack>
              <Button variant="contained" fullWidth onClick={() => orderMut.mutate()} disabled={orderMut.isPending}>
                Send order to kitchen
              </Button>
              {orderMut.isSuccess && <Alert severity="success" sx={{ mt: 1 }}>Order sent. A waiter will confirm shortly.</Alert>}
              {orderMut.isError && <Alert severity="error" sx={{ mt: 1 }}>Could not place order.</Alert>}
            </CardContent>
          </Card>
        )}

        <Typography variant="subtitle2" sx={{ mb: 1 }}>Order status</Typography>
        <Stack spacing={1}>
          {(statusQ.data?.orders ?? []).slice().reverse().map((o: { status?: string; title?: string; product_name?: string }, i: number) => (
            <Alert key={i} severity={o.status === "new" ? "info" : "success"}>
              {String(o.title || o.product_name)} — {String(o.status)}
            </Alert>
          ))}
          {!statusQ.data?.orders?.length && <Alert severity="info">No active orders yet.</Alert>}
        </Stack>
        {(contact || footer) && (
          <Box sx={{ mt: 3, pt: 2, borderTop: "1px solid #e2e8f0" }}>
            {contact ? <Typography variant="body2" color="text.secondary">{contact}</Typography> : null}
            {footer ? <Typography variant="caption" color="text.secondary">{footer}</Typography> : null}
          </Box>
        )}
      </Box>
    </Box>
  );
}
