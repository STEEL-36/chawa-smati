# Sales Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** POS checkout or direct cash sale submission (`POST /api/v1/sales`).
*   **Database Tables Affected:**
    *   `sales` (`SaleRow`): Inserts transaction record.
    *   `products` (`ProductRow`): Decrements `stock` (if `product_type` is `"storable"`).
    *   `inventory_movements` (`InventoryMovementRow`): Logs a decrement movement of type `"SALE"` with reference `"POS-<sale_id>"`.
    *   `journal_entries` (`JournalEntryRow`): Creates a standard General Ledger (GL) journal envelope.
    *   `journal_lines` (`JournalLineRow`): Inserts 4 balanced splits.
*   **Services Called:**
    *   `SalesService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   `InventoryService` (product catalog lookup)
    *   `AccountsService` (ledger posting helper)
*   **Journals Posted:**
    *   **Dr** Account `1000` (Cash received): Total revenue
    *   **Cr** Account `4000` (Sales revenue): Total revenue
    *   **Dr** Account `5000` (COGS): Total product cost (if storable)
    *   **Cr** Account `1200` (Inventory Asset): Total product cost (if storable)
*   **Inventory Movements:** Decrements storable physical inventory stock.
*   **CRM Updates:** **NONE**. Direct POS sales do not support linking or updating CRM contacts or opportunities.
*   **Dashboard Updates:** Feeds monthly revenue totals, gross profit margin calculations, transaction counts, and chart data on `/api/v1/dashboard`.
*   **Reports Affected:** Daily Sales Report, Sales by Product Report, Trial Balance, Profit & Loss Statement, and Balance Sheet.

---

## 2. Integration Status & Analysis

### Connected Modules
*   **Sales → Inventory:** Decrements stock and inserts movement history.
*   **Sales → Accounts:** Automatically books balanced journal entries.
*   **Sales → Dashboard/Reports:** Updates performance indicators and financial statements.

### Missing Connections
*   **Sales → CRM:** Direct retail checkout via `SalesService.create_sale()` lacks a parameter to accept `customer_id` or link transactions to a customer profile. While the `sales` table has a `customer_id` column, it remains empty (orphaned) for direct sales (it is only populated when a sale originates from an invoice confirmation).

### Partial Connections
*   **Sales → Discount Approval:** Direct checkout at a price below list triggers the creation of a `DiscountRequestRow`. Stock is only decremented and GL entries posted after a Manager or Admin approves the request.

### Unused Tables
*   None.

### Unused Services
*   None.

### Orphaned Data Paths
*   **`sales.customer_id`:** Unused for POS sales; no mechanism in the checkout API supports mapping this field.
