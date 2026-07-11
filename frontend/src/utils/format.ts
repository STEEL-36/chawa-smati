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

export function apiErrorMessage(err: unknown): string {
  const ax = err as { response?: { data?: { detail?: string } }; message?: string };
  return ax?.response?.data?.detail || ax?.message || "Request failed";
}
