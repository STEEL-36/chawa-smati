/** Format numbers as TZS currency (default workspace currency). */
export function formatMoney(value: number, currency = "TZS"): string {
  try {
    return new Intl.NumberFormat("en-TZ", {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(value ?? 0);
  } catch {
    return `${currency} ${Number(value ?? 0).toLocaleString()}`;
  }
}

export function formatDate(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleDateString();
}

export function apiErrorMessage(err: unknown, fallback = "Request failed"): string {
  const ax = err as {
    response?: { data?: { detail?: unknown; message?: unknown } };
    message?: string;
  };
  const detail = ax?.response?.data?.detail ?? ax?.response?.data?.message;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const msg = (item as { msg?: unknown }).msg;
          const loc = (item as { loc?: unknown }).loc;
          const where = Array.isArray(loc)
            ? loc.filter((p) => p !== "body").join(".")
            : "";
          if (typeof msg === "string" && msg.trim()) {
            return where ? `${where}: ${msg}` : msg;
          }
        }
        return "";
      })
      .filter(Boolean);
    if (parts.length) return parts.join(" ");
  }
  if (detail && typeof detail === "object") {
    const msg = (detail as { msg?: unknown; message?: unknown }).msg
      ?? (detail as { message?: unknown }).message;
    if (typeof msg === "string" && msg.trim()) return msg;
  }
  if (typeof ax?.message === "string" && ax.message.trim()) return ax.message;
  return fallback;
}
