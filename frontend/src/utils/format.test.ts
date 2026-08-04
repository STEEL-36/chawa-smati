import { describe, it, expect } from "vitest";
import { formatMoney, formatDate, apiErrorMessage } from "@/utils/format";

describe("format utilities", () => {
  it("formats currency with symbol", () => {
    expect(formatMoney(1500, "TZS")).toContain("1");
  });

  it("formats date strings", () => {
    const result = formatDate("2026-01-15T10:00:00Z");
    expect(result).toBeTruthy();
  });

  it("flattens FastAPI validation detail arrays", () => {
    const msg = apiErrorMessage({
      response: {
        data: {
          detail: [
            { loc: ["body", "email"], msg: "value is not a valid email address", type: "value_error" },
          ],
        },
      },
    });
    expect(msg).toContain("email");
    expect(msg).toContain("valid email");
  });

  it("passes through string detail", () => {
    expect(apiErrorMessage({ response: { data: { detail: "Email already registered." } } })).toBe(
      "Email already registered.",
    );
  });
});
