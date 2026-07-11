import { describe, it, expect } from "vitest";
import { apiErrorMessage } from "@/utils/format";

describe("apiErrorMessage", () => {
  it("extracts FastAPI detail", () => {
    const err = { response: { data: { detail: "Not authenticated" } } };
    expect(apiErrorMessage(err)).toBe("Not authenticated");
  });

  it("falls back to message", () => {
    expect(apiErrorMessage(new Error("network"))).toBe("network");
  });
});
