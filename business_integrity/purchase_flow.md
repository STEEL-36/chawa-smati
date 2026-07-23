# Purchase Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** Creating a vendor bill (`POST /api/v1/accounts/bills`).
*   **Bill Lifecycle & Payout:**
    *   Registers a bill in `bills` with status `"unpaid"`.
    *   Paying the bill (`POST /api/v1/accounts/bills/{id}/pay`) transitions status to `"paid"`.
*   **Database Tables Affected:**
    *   `bills` (`BillRow`): Updates status and registers metadata.
*   **Services Called:**
    *   `AccountsService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **Journals Posted:** **NONE**. Creating or paying a bill does not generate balanced debit/credit journal entries in the General Ledger.
*   **Inventory Movements:** **NONE**. Registering or paying a bill does not increment stock levels or create goods receipt transactions.
*   **CRM Updates:** None.
*   **Dashboard Updates:** Aggregates unpaid bills to counts and forecasts of operational expenditure.
*   **Reports Affected:** Accounts Payable Aging Report.

---

## 2. Integration Status & Analysis

### Connected Modules
*   **Bills → Dashboard:** Updates unpaid liabilities indicators.
*   **Bills → Reports:** Updates aging calculations.

### Missing Connections
*   **Bills → Inventory (No Goods Receipt):** The system lacks a purchase receipt workflow. Creating or paying a vendor bill does not increment product stock, requiring staff to manually adjust stock levels when goods arrive.
*   **Bills → Accounts (No GL Ledger Entries):** Creating a bill does not debit inventory/expenses or credit accounts payable in the General Ledger. Paying the bill does not debit accounts payable or credit cash. The transaction exists only as a metadata record in `BillRow`.

### Partial Connections
*   **Vendor Tracking:** Vendor names are saved as free-text strings (`BillRow.vendor_name`) instead of linking to a structured Supplier/Vendor database model.

### Unused Tables
*   None.

### Unused Services
*   None.

### Orphaned Data Paths
*   **Accounts Payable Disconnect:** AP outstanding vendor balances are calculated on-the-fly in `get_ap_aging()` by summing unpaid `BillRow` records. They are not reconciled with the Accounts Payable ledger balances, which can lead to reporting discrepancies.
