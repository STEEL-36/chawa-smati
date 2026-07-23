# Invoice Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** Invoice generation (`POST /api/v1/invoices`).
*   **Workflows & Status Transitions:**
    *   `Draft`: Creation stage. Allows addition/removal of lines. No stock or financial impact.
    *   `Confirmed`: Transition stage (`POST /api/v1/invoices/{id}/confirm`).
        *   Decrements stock of storable products.
        *   Creates `SaleRow` records for each invoice line.
        *   Logs `"SALE"` movements in `inventory_movements`.
        *   Posts double-entry GL journal entries for Accounts Receivable (AR) and Cost of Goods Sold (COGS).
    *   `Paid`: Transition stage (`POST /api/v1/invoices/{id}/payments`).
        *   Registers payments in `invoice_payments`.
        *   Posts Cash Receipt journal entries to the GL.
*   **Database Tables Affected:**
    *   `invoices`, `invoice_lines`, `invoice_payments`
    *   `sales`, `products` (stock counts), `inventory_movements`
    *   `journal_entries`, `journal_lines`
*   **Services Called:**
    *   `InvoiceService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
    *   `InventoryService` (stock decrements)
    *   `AccountsService` (journal creation)
*   **Journals Posted:**
    *   **On Confirm (AR booking):** Dr Accounts Receivable `1100`, Cr Sales `4000`, Cr VAT Payable `2100`
    *   **On Confirm (COGS booking):** Dr COGS `5000`, Cr Inventory Asset `1200`
    *   **On Payment (Receipt booking):** Dr Cash `1000`, Cr Accounts Receivable `1100`
*   **Inventory Movements:** Decrements storable product stock on confirm and logs `"SALE"` movements.
*   **CRM Updates:** Links to `crm_contacts` profile via `customer_id`.
*   **Dashboard Updates:** Aggregates outstanding invoice amounts into Accounts Receivable balances and adds paid invoice amounts to cash balances.
*   **Reports Affected:** Accounts Receivable Aging Report, Income Statement (Profit & Loss), Balance Sheet, Sales Daily Report, and Tax (VAT) reports.

---

## 2. Integration Status & Analysis

### Connected Modules
*   **Invoices → Inventory & Sales:** Stock is decremented and sale rows are created during invoice confirmation.
*   **Invoices → Accounts:** Standard double-entry entries are booked upon confirmation and receipt of payment.
*   **Invoices → CRM:** Links directly to CRM contacts.

### Missing Connections
*   **Invoices → CRM Opportunities:** There is no automated connection linking invoices to CRM opportunities. Winning a deal does not generate an invoice draft, nor does confirming an invoice mark a corresponding opportunity as won.

### Partial Connections
*   **Invoice Payments:** Payment collection registers paid invoices but does not automate receipt scanning or print/mail dispatch integrations.

### Unused Tables
*   None.

### Unused Services
*   None.

### Orphaned Data Paths
*   **Cancellation Cleanup Leak:** If an invoice is cancelled (`POST /api/v1/invoices/{id}/cancel` triggers `r.status = "Cancelled"`), the codebase does not reverse the database updates made during confirmation. Specifically, **stock is not restored**, **the enqueued `SaleRow` records are not deleted or marked inactive**, and **no reversing journal entries are posted** to the General Ledger. The system leaves the financial ledger and inventory records unchanged from the confirmed state, creating orphaned transaction history.
