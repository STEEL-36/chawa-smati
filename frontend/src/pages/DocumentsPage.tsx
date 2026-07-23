import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle,
  MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import SectionTabs from "@/components/SectionTabs";
import DataTable from "@/components/DataTable";
import FileUpload from "@/components/FileUpload";
import { useAuthStore } from "@/store/authStore";
import { apiErrorMessage, formatDate } from "@/utils/format";
import {
  acknowledgeDocument,
  archiveDocument,
  deleteLetterTemplate,
  deleteStaffDocument,
  downloadLetterTemplate,
  downloadStaffDocument,
  fetchInboxDocuments,
  fetchLetterTemplates,
  fetchMyDocuments,
  registerLetterTemplate,
  registerStaffDocument,
} from "@/services/documents";
import { fetchClaimRouting } from "@/services/settings";

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** Mirrors models/models.py DOC_TYPES / RECIPIENT_ROLES / TEMPLATE_TYPES. */
const DOC_TYPES = ["Letter", "Receipt", "Bank Slip", "Report", "Contract", "Other"];
const RECIPIENT_ROLES = [
  "hr", "accountant", "manager", "sales", "admin", "inventory",
  "restaurant_cashier", "restaurant_waiter", "restaurant_kitchen",
];
const TEMPLATE_TYPES = [
  "Offer Letter", "Termination", "Warning", "Leave Approval",
  "Promotion", "Contract", "Other",
];
const DEPARTMENTS = ["HR", "Finance", "Sales", "Operations", "General"];

function statusLabel(status: string, senderListing: boolean) {
  const s = (status || "").toLowerCase();
  if (senderListing) {
    if (s === "pending") return "Awaiting reply";
    if (s === "acknowledged") return "Acknowledged";
    if (s === "archived") return "Archived";
  } else {
    if (s === "pending") return "Needs review";
    if (s === "acknowledged") return "Acknowledged";
    if (s === "archived") return "Archived";
  }
  return status || "—";
}

/** Mirrors ui/documents_view.py build_documents tab IA. */
export default function DocumentsPage() {
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.role) || "";
  const canInbox = RECIPIENT_ROLES.includes(role);
  const canUploadTemplate = role === "hr" || role === "admin";

  const [open, setOpen] = useState(false);
  const [tplOpen, setTplOpen] = useState(false);
  const [pending, setPending] = useState<{ id: number; token: string } | null>(null);
  const [tplPending, setTplPending] = useState<{ id: number; token: string } | null>(null);
  const [meta, setMeta] = useState({ title: "", doc_type: "Letter", recipient_role: "manager" });
  const [tplMeta, setTplMeta] = useState({
    title: "", department: "General", template_type: "Offer Letter",
  });
  const [msg, setMsg] = useState("");

  const routingQ = useQuery({ queryKey: ["settings", "routing"], queryFn: fetchClaimRouting });
  // Flet: default Send To from claim routing for current role
  useEffect(() => {
    const raw = routingQ.data as { routes?: { from_role?: string; to_role?: string }[] } | { from_role?: string; to_role?: string }[] | undefined;
    const rows = Array.isArray(raw) ? raw : (raw?.routes ?? []);
    const match = rows.find((r) => String(r.from_role || "").toLowerCase() === role.toLowerCase());
    if (match?.to_role) {
      setMeta((m) => ({ ...m, recipient_role: String(match.to_role) }));
    }
  }, [routingQ.data, role]);

  const myQ = useQuery({ queryKey: ["documents", "mine"], queryFn: fetchMyDocuments });
  const inboxQ = useQuery({
    queryKey: ["documents", "inbox"],
    queryFn: fetchInboxDocuments,
    enabled: canInbox,
  });
  const tplQ = useQuery({ queryKey: ["documents", "templates"], queryFn: fetchLetterTemplates });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["documents"] });

  const registerMut = useMutation({
    mutationFn: () => registerStaffDocument({
      session_id: pending!.id,
      token: pending!.token,
      ...meta,
    }),
    onSuccess: () => {
      invalidate();
      setOpen(false);
      setPending(null);
      setMsg("Document uploaded.");
    },
    onError: (e) => setMsg(apiErrorMessage(e)),
  });

  const tplMut = useMutation({
    mutationFn: () => registerLetterTemplate({
      session_id: tplPending!.id,
      token: tplPending!.token,
      ...tplMeta,
    }),
    onSuccess: () => {
      invalidate();
      setTplOpen(false);
      setTplPending(null);
      setMsg("Template uploaded.");
    },
    onError: (e) => setMsg(apiErrorMessage(e)),
  });

  const ackMut = useMutation({
    mutationFn: acknowledgeDocument,
    onSuccess: invalidate,
  });
  const archiveMut = useMutation({
    mutationFn: archiveDocument,
    onSuccess: invalidate,
  });
  const delMut = useMutation({
    mutationFn: deleteStaffDocument,
    onSuccess: invalidate,
  });
  const delTplMut = useMutation({
    mutationFn: deleteLetterTemplate,
    onSuccess: invalidate,
  });
  const dlMut = useMutation({
    mutationFn: async ({ id, name }: { id: number; name: string }) => {
      const blob = await downloadStaffDocument(id);
      triggerBlobDownload(blob, name || `document-${id}`);
    },
  });
  const dlTplMut = useMutation({
    mutationFn: async ({ id, name }: { id: number; name: string }) => {
      const blob = await downloadLetterTemplate(id);
      triggerBlobDownload(blob, name || `template-${id}`);
    },
  });

  const tabs = useMemo(() => {
    const list: Array<{ id: string; label: string; content: ReactNode }> = [
      {
        id: "my_docs",
        label: "My Documents",
        content: (
          <Stack spacing={2}>
            <Typography variant="body2" color="text.secondary">
              Upload letters, receipts, and bank slips. Awaiting reply means the recipient has not acknowledged yet.
            </Typography>
            <FileUpload
              category="staff_doc"
              label="Upload document"
              accept=".pdf,.doc,.docx,.png,.jpg"
              onComplete={(session) => {
                setPending({ id: session.id, token: session.token });
                setOpen(true);
              }}
            />
            <DataTable
              columns={[
                { id: "title", label: "Title" },
                { id: "doc_type", label: "Type" },
                {
                  id: "status",
                  label: "Status",
                  render: (r) => statusLabel(String((r as { status?: string }).status ?? ""), true),
                },
                { id: "recipient_role", label: "Send To" },
                {
                  id: "created_at",
                  label: "Date",
                  render: (r) => formatDate((r as { created_at?: string }).created_at),
                },
                {
                  id: "actions",
                  label: "",
                  render: (r) => (
                    <Stack direction="row" spacing={0.5}>
                      <Button
                        size="small"
                        onClick={() => dlMut.mutate({
                          id: (r as { id: number }).id,
                          name: String((r as { file_name?: string }).file_name || (r as { title?: string }).title || "document"),
                        })}
                      >
                        Download
                      </Button>
                      <Button
                        size="small"
                        onClick={() => archiveMut.mutate((r as { id: number }).id)}
                      >
                        Archive
                      </Button>
                      <Button
                        size="small"
                        color="error"
                        onClick={() => delMut.mutate((r as { id: number }).id)}
                      >
                        Delete
                      </Button>
                    </Stack>
                  ),
                },
              ]}
              rows={(myQ.data as Record<string, unknown>[]) ?? []}
              loading={myQ.isLoading}
              emptyMessage="No documents uploaded yet."
              groupBy={{
                getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
              }}
            />
          </Stack>
        ),
      },
    ];

    if (canInbox) {
      list.push({
        id: "inbox",
        label: "Inbox",
        content: (
          <Stack spacing={2}>
            <Typography variant="body2" color="text.secondary">
              Documents sent to your role. Acknowledge after review.
            </Typography>
            <DataTable
              columns={[
                { id: "title", label: "Title" },
                { id: "doc_type", label: "Type" },
                {
                  id: "status",
                  label: "Status",
                  render: (r) => statusLabel(String((r as { status?: string }).status ?? ""), false),
                },
                {
                  id: "created_at",
                  label: "Date",
                  render: (r) => formatDate((r as { created_at?: string }).created_at),
                },
                {
                  id: "actions",
                  label: "",
                  render: (r) => (
                    <Stack direction="row" spacing={0.5}>
                      <Button
                        size="small"
                        onClick={() => dlMut.mutate({
                          id: (r as { id: number }).id,
                          name: String((r as { file_name?: string }).file_name || (r as { title?: string }).title || "document"),
                        })}
                      >
                        Download
                      </Button>
                      {(r as { status?: string }).status === "pending" ? (
                        <Button
                          size="small"
                          variant="contained"
                          onClick={() => ackMut.mutate((r as { id: number }).id)}
                        >
                          Acknowledge
                        </Button>
                      ) : null}
                    </Stack>
                  ),
                },
              ]}
              rows={(inboxQ.data as Record<string, unknown>[]) ?? []}
              loading={inboxQ.isLoading}
              emptyMessage="No documents in inbox."
              groupBy={{
                getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
              }}
            />
          </Stack>
        ),
      });
    }

    list.push({
      id: "templates",
      label: "Letter Templates",
      content: (
        <DataTable
          columns={[
            { id: "title", label: "Title" },
            { id: "department", label: "Department" },
            { id: "template_type", label: "Type" },
            { id: "is_active", label: "Active" },
            {
              id: "actions",
              label: "",
              render: (r) => (
                <Stack direction="row" spacing={0.5}>
                  <Button
                    size="small"
                    onClick={() => dlTplMut.mutate({
                      id: (r as { id: number }).id,
                      name: String((r as { file_name?: string }).file_name || (r as { title?: string }).title || "template"),
                    })}
                  >
                    Download
                  </Button>
                  {canUploadTemplate && (
                    <Button
                      size="small"
                      color="error"
                      onClick={() => delTplMut.mutate((r as { id: number }).id)}
                    >
                      Delete
                    </Button>
                  )}
                </Stack>
              ),
            },
          ]}
          rows={(tplQ.data as Record<string, unknown>[]) ?? []}
          loading={tplQ.isLoading}
          emptyMessage="No letter templates yet."
          groupBy={{
            getKey: (r) => String((r as { department?: string }).department ?? "").trim() || "General",
          }}
        />
      ),
    });

    if (canUploadTemplate) {
      list.push({
        id: "upload_template",
        label: "Upload Template",
        content: (
          <Stack spacing={2} maxWidth={560}>
            <Typography variant="body2" color="text.secondary">
              HR and admins can upload letter templates for all departments.
            </Typography>
            <FileUpload
              category="template"
              label="Upload letter template"
              accept=".pdf,.doc,.docx"
              onComplete={(session) => {
                setTplPending({ id: session.id, token: session.token });
                setTplOpen(true);
              }}
            />
          </Stack>
        ),
      });
    }

    return list;
  }, [canInbox, canUploadTemplate, myQ.data, myQ.isLoading, inboxQ.data, inboxQ.isLoading, tplQ.data, tplQ.isLoading, ackMut, archiveMut, delMut, delTplMut, dlMut, dlTplMut]);

  return (
    <div>
      <PageHeader title="Documents & Letters" subtitle="Upload, send and download documents" />
      {msg && (
        <Alert
          severity={msg.toLowerCase().includes("fail") || msg.toLowerCase().includes("error") ? "error" : "success"}
          sx={{ mb: 2 }}
          onClose={() => setMsg("")}
        >
          {msg}
        </Alert>
      )}
      <SectionTabs tabs={tabs} />

      <Dialog open={open} onClose={() => setOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>Register document</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField
              label="Document Title"
              placeholder="e.g. Monthly Expense Receipt"
              value={meta.title}
              onChange={(e) => setMeta({ ...meta, title: e.target.value })}
              fullWidth
              required
            />
            <TextField
              select
              label="Document Type"
              value={meta.doc_type}
              onChange={(e) => setMeta({ ...meta, doc_type: e.target.value })}
              fullWidth
            >
              {DOC_TYPES.map((d) => (
                <MenuItem key={d} value={d}>{d}</MenuItem>
              ))}
            </TextField>
            <TextField
              select
              label="Send To"
              value={meta.recipient_role}
              onChange={(e) => setMeta({ ...meta, recipient_role: e.target.value })}
              fullWidth
            >
              {RECIPIENT_ROLES.map((r) => (
                <MenuItem key={r} value={r}>{r}</MenuItem>
              ))}
            </TextField>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            onClick={() => registerMut.mutate()}
            disabled={!meta.title.trim()}
          >
            Save
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={tplOpen} onClose={() => setTplOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>Upload Template</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField
              label="Title"
              value={tplMeta.title}
              onChange={(e) => setTplMeta({ ...tplMeta, title: e.target.value })}
              fullWidth
              required
            />
            <TextField
              select
              label="Department"
              value={tplMeta.department}
              onChange={(e) => setTplMeta({ ...tplMeta, department: e.target.value })}
              fullWidth
            >
              {DEPARTMENTS.map((d) => (
                <MenuItem key={d} value={d}>{d}</MenuItem>
              ))}
            </TextField>
            <TextField
              select
              label="Template Type"
              value={tplMeta.template_type}
              onChange={(e) => setTplMeta({ ...tplMeta, template_type: e.target.value })}
              fullWidth
            >
              {TEMPLATE_TYPES.map((t) => (
                <MenuItem key={t} value={t}>{t}</MenuItem>
              ))}
            </TextField>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setTplOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            onClick={() => tplMut.mutate()}
            disabled={!tplMeta.title.trim()}
          >
            Save
          </Button>
        </DialogActions>
      </Dialog>
    </div>
  );
}
