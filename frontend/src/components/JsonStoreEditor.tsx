import { useState } from "react";
import { Alert, Box, Button, Stack, TextField } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import { apiErrorMessage } from "@/utils/format";

interface JsonStoreEditorProps {
  title: string;
  queryKey: string;
  fetchUrl: string;
  saveUrl?: string;
  fields?: { key: string; label: string; multiline?: boolean }[];
}

export default function JsonStoreEditor({
  title,
  queryKey,
  fetchUrl,
  saveUrl,
  fields = [],
}: JsonStoreEditorProps) {
  const qc = useQueryClient();
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Record<string, string>>({});

  const { data, isLoading } = useQuery({
    queryKey: [queryKey],
    queryFn: async () => {
      const { data: res } = await api.get(fetchUrl);
      return res as Record<string, unknown>;
    },
  });

  const saveMut = useMutation({
    mutationFn: async (payload: Record<string, unknown>) => {
      const { data: res } = await api.put(saveUrl || fetchUrl, payload);
      return res;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: [queryKey] }),
    onError: (e) => setError(apiErrorMessage(e)),
  });

  const appendItem = (key: string) => {
    const raw = draft[key] || "";
    if (!raw.trim()) return;
    const list = Array.isArray(data?.[key]) ? [...(data?.[key] as unknown[])] : [];
    try {
      const parsed = JSON.parse(raw);
      list.push(parsed);
    } catch {
      list.push({ name: raw, id: Date.now() });
    }
    saveMut.mutate({ ...(data || {}), [key]: list });
    setDraft({ ...draft, [key]: "" });
  };

  if (isLoading) return <Box>Loading…</Box>;

  return (
    <Box>
      <Alert severity="info" sx={{ mb: 2 }}>
        {title} — data is stored per workspace (same as legacy Flet JSON stores).
      </Alert>
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      {fields.map((f) => (
        <Stack key={f.key} direction={{ xs: "column", sm: "row" }} spacing={1} sx={{ mb: 2 }}>
          <TextField
            label={f.label}
            value={draft[f.key] || ""}
            onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
            multiline={f.multiline}
            fullWidth
            placeholder='Name or {"name":"..."} JSON'
          />
          <Button variant="contained" onClick={() => appendItem(f.key)} sx={{ minWidth: 120 }}>
            Add
          </Button>
        </Stack>
      ))}
      <Box component="pre" sx={{ fontSize: 12, overflow: "auto", bgcolor: "background.paper", p: 2, borderRadius: 1 }}>
        {JSON.stringify(data, null, 2)}
      </Box>
    </Box>
  );
}
