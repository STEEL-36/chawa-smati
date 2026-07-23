# Restaurant Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** Order placement by staff (`place_staff_order`) or customers scanning table QR codes.
*   **Dining Operations & Kitchen State:**
    *   State is written to the organization-specific local JSON database file `uploads/restaurant_ops_org_{org_id}.json`.
    *   Creates a kitchen ticket (`tickets` array in JSON file) in status `"pending"`.
*   **Serving and Sales Posting:**
    *   Kitchen completes ticket and cashier calls `post_ticket_sale(ticket_id)`.
    *   Resolves menu item mapping to the product catalog. If mapped to an inventory product, calls `SalesService.create_sale()` which decrements physical stock and posts sales journals.
    *   Ensures a draft invoice exists for the table (`invoices` table in SQL database) and adds a line item for the served ticket.
*   **Checkout & Settlement Approval:**
    *   Cashier triggers settlement and calls `approve_settlement(ticket_id)`.
    *   Ensures all tickets are posted as sales and synced to the SQL draft invoice.
    *   Confirms the invoice and marks it paid:
        *   `InvoiceService.confirm(invoice_id, post_journals=False)`
        *   `InvoiceService.mark_paid(invoice_id, post_journals=False)`
        *   **Double-Booking Protection:** By passing `post_journals=False`, the system prevents duplicate accounting entries since revenue, cash receipts, and COGS are already booked in the General Ledger when the individual POS sale tickets are marked served.
*   **Database Tables & Files Affected:**
    *   `uploads/restaurant_ops_org_{org_id}.json` (JSON state database file)
    *   `invoices`, `invoice_lines`, `sales`
    *   `products` (stock counts), `inventory_movements`
    *   `journal_entries`, `journal_lines`
*   **Services Called:**
    *   `RestaurantService` in [services/restaurant_service.py](file:///E:/deskreen-master/zenith_v5/services/restaurant_service.py)
    *   `SalesService` (POS sales and stock decrements)
    *   `InvoiceService` (settlement invoice finalization)

---

## 2. Integration Status & Analysis

### Connected Modules
*   **Restaurant → Sales:** Individual tickets decrement physical inventory and book cash/COGS journal entries in the General Ledger.
*   **Restaurant → Invoices:** Table checkout generates a settled, marked-paid customer invoice.

### Missing Connections
*   **Restaurant → CRM:** Restaurant ordering does not capture customer profile details, leaving these POS transactions unlinked from the CRM contacts database.

### Partial Connections
*   **JSON-SQL State Split:** Active operational states (dining tables occupied status, active kitchen tickets, pending settlements) reside in a local JSON file (`uploads/restaurant_ops_org_{org_id}.json`), while finalized invoices, payments, and stock changes are saved in PostgreSQL.

### Unused Tables
*   None.

### Unused Services
*   None.

### Orphaned Data Paths
*   **Unlinked Served Items:** If a restaurant menu item is not mapped to an inventory product ID (linked via `served_items`), marking it served skips `SalesService.create_sale()`. This allows checkout to complete without decrementing stock or posting journal entries, leaving these sales unrecorded in the ledger.
*   **Local State Disconnection:** Server resets or JSON file deletions erase active dining table sessions, as they do not persist in PostgreSQL.
