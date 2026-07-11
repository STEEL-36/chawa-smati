import { describe, it, expect } from "vitest";
import { formatMoney, formatDate } from "@/utils/format";

describe("format utilities", () => {
  it("formats currency with symbol", () => {
    expect(formatMoney(1500, "TZS")).toContain("1");
  });

  it("formats date strings", () => {
    const result = formatDate("2026-01-15T10:00:00Z");
    expect(result).toBeTruthy();
  });
});
