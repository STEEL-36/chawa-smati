# Transfer Token Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** Creating a stock request (`TransferTokenService.create_stock_request()`).
*   **Token-Based Transfer Pipeline:**
    *   `Draft`: Request is registered, specifying the destination branch and items.
    *   `Requested`: Alphanumeric token is generated and cryptographically signed (`generate_token()`).
    *   `Dispatched` (Fulfillment): The supplier validates the token (`validate_token()`), locks the product row, deducts stock, logs a `"TRANSFER_OUT"` movement, and marks the request dispatched (`dispatch_transfer()`).
    *   `Received` (Completion): The recipient validates arrivals, increments stock, logs a `"TRANSFER_IN"` movement, and marks the request received (`receive_transfer()`).
*   **Inter-Business Sale Mode Side Effects:**
    *   If `transfer_mode` is set to `"inter_business_sale"`, receiving the transfer triggers:
        *   Creates a `SaleRow` in the supplying organization database context.
        *   Creates a `BillRow` in the receiving organization database context.
*   **Database Tables Affected:**
    *   `inventory_transfer_requests`, `inventory_transfer_request_items`, `inventory_transfer_audit`
    *   `products` (stock counts), `inventory_movements`
    *   `sales` (on inter-business completion), `bills` (on inter-business completion)
*   **Services Called:**
    *   `TransferTokenService` in [services/transfer_token_service.py](file:///E:/deskreen-master/zenith_v5/services/transfer_token_service.py)
*   **Journals Posted:** **NONE**. Even in `"inter_business_sale"` mode, the enqueued `SaleRow` and `BillRow` records are inserted directly in the database session without calling `SalesService` or `AccountsService` methods, completely bypassing double-entry ledger postings.
*   **Inventory Movements:** Mapped: decrement on dispatch (type `"TRANSFER_OUT"`), increment on receipt (type `"TRANSFER_IN"`).
*   **CRM Updates:** None.
*   **Dashboard Updates:** Stock balances are updated.
*   **Reports Affected:** Inventory Valuation Report, Inventory Movements Report, and Audit Trails.

---

## 2. Integration Status & Analysis

### Connected Modules
*   **Transfers → Inventory:** Decrements stock at the supplying organization and increments stock at the receiving organization (creating products at the destination if they are missing).

### Missing Connections
*   **Transfers → Accounts (Double-Entry Ledger Bypassed):** Inter-business sales transfers create `SaleRow` and `BillRow` database records but bypass the double-entry accounting ledger. The change in inventory valuation and cash receivables/payables is not posted to the GL, requiring manual adjustments.

### Partial Connections
*   **Sales and Bills:** Database records are created but bypass service-layer business rules and ledger triggers.

### Unused Tables
*   None.

### Unused Services
*   `SalesService` and `AccountsService` references are defined in the constructor but are not called during execution.

### Orphaned Data Paths
*   **Unposted Inter-Business Records:** Inter-business sales create disconnected `SaleRow` and `BillRow` records that lack matching GL journal entries, which can lead to valuation discrepancies.
