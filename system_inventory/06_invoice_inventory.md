# Invoice Lifecycle Technical Inventory

## 1. Database Tables
*   `invoices`: Main invoice record.
    *   **Columns:** `id`, `organization_id`, `invoice_number`, `customer_name`, `customer_email`, `customer_address`, `due_date`, `status` ("Draft", "Confirmed", "Partially Paid", "Paid", "Cancelled"), `amount_paid`, `vat_percent`, `discount_percent`, `notes`, `customer_id` (FK `crm_contacts.id`), `pdf_path`, `pdf_generated_at`, `created_by`, `created_at`
*   `invoice_lines`: Itemized lines.
    *   **Columns:** `id`, `invoice_id` (FK `invoices.id`), `product_id` (FK `products.id`), `product_name`, `quantity`, `unit_price`, `description`
*   `invoice_payments`: Payment history logs.
    *   **Columns:** `id`, `invoice_id` (FK `invoices.id`), `amount`, `payment_method`, `reference`, `created_at`

---

## 2. Services & APIs
*   **Service Class:** `InvoiceService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **API Router:** [backend/app/api/v1/invoices.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/invoices.py)
*   **Routes:**
    *   `POST /api/v1/invoices` -> `create_invoice(body: InvoiceCreateIn)`
    *   `GET /api/v1/invoices/{invoice_id}` -> `get_invoice(invoice_id)`
    *   `POST /api/v1/invoices/{invoice_id}/lines` -> `add_line(invoice_id, body: InvoiceLineIn)`
    *   `DELETE /api/v1/invoices/{invoice_id}/lines/{line_id}` -> `remove_line(invoice_id, line_id)`
    *   `POST /api/v1/invoices/{invoice_id}/confirm` -> `confirm_invoice(invoice_id)`
    *   `POST /api/v1/invoices/{invoice_id}/payments` -> `receive_payment(invoice_id, body: InvoicePaymentIn)`
    *   `POST /api/v1/invoices/{invoice_id}/cancel` -> `cancel_invoice(invoice_id)`
    *   `GET /api/v1/invoices/{invoice_id}/pdf` -> `download_pdf(invoice_id)`

---

## 3. Invoice Lifecycle Stages

### Draft State
*   **Trigger:** `InvoiceService.create_invoice()` inserts an `InvoiceRow` with status `"Draft"`.
*   **Actions Allowed:** Can add lines (`add_line`) or remove lines (`remove_line`). No accounting or stock effects are booked.

### Confirmed State
*   **Trigger:** `InvoiceService.confirm(invoice_id)`.
*   **Actions Execution:**
    1.  Locks database rows of storable products.
    2.  Deducts stock levels and inserts `InventoryMovementRow` records (type `"SALE"`, reference `INV-<number>`).
    3.  Creates matching `SaleRow` records for each line item.
    4.  Fails closed on accounting post:
        *   Posts AR: `AccountsService.post_invoice_confirm_journal` books:
            *   **Dr** Account `1100` (Accounts Receivable) - Total invoice value
            *   **Cr** Account `4000` (Sales revenue) - Subtotal
            *   **Cr** Account `2100` (VAT payable) - VAT amount
        *   Posts COGS: `AccountsService.post_invoice_cogs_journal` books:
            *   **Dr** Account `5000` (Cost of goods sold) - Total product costs
            *   **Cr** Account `1200` (Inventory asset) - Total product costs
        *   *If GL posting fails, the transaction is rolled back, the invoice is reverted to `"Draft"`, and stock levels are restored.*

### Paid / Partially Paid State
*   **Trigger:** `InvoiceService.receive_payment(invoice_id, amount, payment_method, reference)`.
*   **Actions Execution:**
    1.  Creates `InvoicePaymentRow` record.
    2.  Increments `InvoiceRow.amount_paid`.
    3.  If `amount_paid >= total`, moves status to `"Paid"`. Otherwise, moves status to `"Partially Paid"`.
    4.  Fails closed on accounting post:
        *   Posts Cash Receipt: `AccountsService.post_payment_journal` books:
            *   **Dr** Account `1000` (Cash received) - Payment amount
            *   **Cr** Account `1100` (Accounts Receivable) - Payment amount
        *   *If GL posting fails, payment is rolled back and invoice status is reverted.*

### Cancelled State
*   **Trigger:** `InvoiceService.cancel(invoice_id)`.
*   **Actions Allowed:** Sets status to `"Cancelled"`. Only allowed if current status is NOT `"Paid"`.

---

## 4. Integrations
*   **CRM Integration:** The field `customer_id` links the invoice directly to `crm_contacts`. If `customer_id` is supplied on invoice creation, the backend queries `CrmContactRow` and populates the contact details.
*   **Document Management Integration:** When a PDF is generated via `InvoiceService.export_pdf`, it is indexed under `documents` with `document_type="pdf"` and `document_agenda="Invoices"` for search retrieval.
*   **Report Integration:** Invoice values feed directly into Income Statement and Balance Sheet computations in [services/business_reports.py](file:///E:/deskreen-master/zenith_v5/services/business_reports.py).
