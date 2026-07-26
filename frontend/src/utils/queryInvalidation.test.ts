import { describe, expect, it, vi } from "vitest";
import {
  invalidateAfterAccountsLedger,
  invalidateAfterClaim,
  invalidateAfterExpense,
  invalidateAfterHrFinance,
  invalidateAfterInventory,
  invalidateAfterInvoice,
  invalidateAfterLeave,
  invalidateAfterRestaurantSettlement,
  invalidateAfterSale,
} from "./queryInvalidation";

function mockQc() {
  return { invalidateQueries: vi.fn() };
}

describe("queryInvalidation", () => {
  it("invalidateAfterSale hits sales inventory dashboard reports accounts manager", () => {
    const qc = mockQc();
    invalidateAfterSale(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual(["sales", "inventory", "dashboard", "reports", "accounts", "manager"]);
  });

  it("invalidateAfterInvoice hits invoices sales inventory accounts dashboard reports", () => {
    const qc = mockQc();
    invalidateAfterInvoice(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual(["invoices", "sales", "inventory", "accounts", "dashboard", "reports"]);
  });

  it("invalidateAfterExpense hits expenses dashboard reports accounts", () => {
    const qc = mockQc();
    invalidateAfterExpense(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual(["expenses", "dashboard", "reports", "accounts"]);
  });

  it("invalidateAfterInventory hits inventory dashboard reports manager restaurant", () => {
    const qc = mockQc();
    invalidateAfterInventory(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual(["inventory", "dashboard", "reports", "manager", "restaurant"]);
  });

  it("invalidateAfterRestaurantSettlement hits restaurant sales inventory invoices dashboard reports accounts", () => {
    const qc = mockQc();
    invalidateAfterRestaurantSettlement(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual([
      "restaurant",
      "sales",
      "inventory",
      "invoices",
      "dashboard",
      "reports",
      "accounts",
    ]);
  });

  it("invalidateAfterClaim hits claims hr accounts manager dashboard", () => {
    const qc = mockQc();
    invalidateAfterClaim(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual(["claims", "hr", "accounts", "manager", "dashboard"]);
  });

  it("invalidateAfterHrFinance hits hr dashboard accounts manager", () => {
    const qc = mockQc();
    invalidateAfterHrFinance(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual(["hr", "dashboard", "accounts", "manager"]);
  });

  it("invalidateAfterLeave hits hr manager", () => {
    const qc = mockQc();
    invalidateAfterLeave(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual(["hr", "manager"]);
  });

  it("invalidateAfterAccountsLedger hits accounts dashboard reports", () => {
    const qc = mockQc();
    invalidateAfterAccountsLedger(qc as never);
    const keys = qc.invalidateQueries.mock.calls.map((c) => c[0].queryKey[0]);
    expect(keys).toEqual(["accounts", "dashboard", "reports"]);
  });
});
