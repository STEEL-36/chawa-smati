import type { QueryClient } from "@tanstack/react-query";

/** After POS / cash sales that touch stock + GL. */
export function invalidateAfterSale(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["sales"] });
  void qc.invalidateQueries({ queryKey: ["inventory"] });
  void qc.invalidateQueries({ queryKey: ["dashboard"] });
  void qc.invalidateQueries({ queryKey: ["reports"] });
  void qc.invalidateQueries({ queryKey: ["accounts"] });
  void qc.invalidateQueries({ queryKey: ["manager"] });
}

/** After invoice create / edit / confirm / paid / cancel (touches sales, stock, GL). */
export function invalidateAfterInvoice(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["invoices"] });
  void qc.invalidateQueries({ queryKey: ["sales"] });
  void qc.invalidateQueries({ queryKey: ["inventory"] });
  void qc.invalidateQueries({ queryKey: ["accounts"] });
  void qc.invalidateQueries({ queryKey: ["dashboard"] });
  void qc.invalidateQueries({ queryKey: ["reports"] });
}

/** After expense create / delete. */
export function invalidateAfterExpense(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["expenses"] });
  void qc.invalidateQueries({ queryKey: ["dashboard"] });
  void qc.invalidateQueries({ queryKey: ["reports"] });
  void qc.invalidateQueries({ queryKey: ["accounts"] });
}

/** After product / stock / transfer mutations. */
export function invalidateAfterInventory(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["inventory"] });
  void qc.invalidateQueries({ queryKey: ["dashboard"] });
  void qc.invalidateQueries({ queryKey: ["reports"] });
  void qc.invalidateQueries({ queryKey: ["manager"] });
  void qc.invalidateQueries({ queryKey: ["restaurant"] });
}

/** After restaurant settle / approve / close (sales + stock + invoice/GL). */
export function invalidateAfterRestaurantSettlement(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["restaurant"] });
  void qc.invalidateQueries({ queryKey: ["sales"] });
  void qc.invalidateQueries({ queryKey: ["inventory"] });
  void qc.invalidateQueries({ queryKey: ["invoices"] });
  void qc.invalidateQueries({ queryKey: ["dashboard"] });
  void qc.invalidateQueries({ queryKey: ["reports"] });
  void qc.invalidateQueries({ queryKey: ["accounts"] });
}

/** After claim submit / approve / reject (HR, Accounts, Manager, self-service). */
export function invalidateAfterClaim(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["claims"] });
  void qc.invalidateQueries({ queryKey: ["hr"] });
  void qc.invalidateQueries({ queryKey: ["accounts"] });
  void qc.invalidateQueries({ queryKey: ["manager"] });
  void qc.invalidateQueries({ queryKey: ["dashboard"] });
}

/** After payroll / salary / employee changes that feed finance predictor. */
export function invalidateAfterHrFinance(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["hr"] });
  void qc.invalidateQueries({ queryKey: ["dashboard"] });
  void qc.invalidateQueries({ queryKey: ["accounts"] });
  void qc.invalidateQueries({ queryKey: ["manager"] });
}

/** After leave approve/reject (HR + Manager queue). */
export function invalidateAfterLeave(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["hr"] });
  void qc.invalidateQueries({ queryKey: ["manager"] });
}

/** After manual journal / bill pay that changes GL balances. */
export function invalidateAfterAccountsLedger(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: ["accounts"] });
  void qc.invalidateQueries({ queryKey: ["dashboard"] });
  void qc.invalidateQueries({ queryKey: ["reports"] });
}
