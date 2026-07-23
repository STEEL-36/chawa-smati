# Sales Workflow Technical Inventory

## 1. Database Tables
*   `sales`: Houses transaction details.
    *   **Columns:** `id`, `organization_id`, `product_id`, `product_name`, `quantity`, `unit_price`, `unit_cost`, `created_at`, `created_by`, `customer_id`, `invoice_id`
*   `discount_requests`: Pending or approved overrides of product list price.
    *   **Columns:** `id`, `organization_id`, `product_id`, `product_name`, `quantity`, `requested_price`, `original_price`, `discount_percentage`, `status` ("pending", "approved", "rejected"), `created_at`, `created_by`, `approved_by`
*   `inventory_movements`: Logged changes to product stock.
    *   **Columns:** `id`, `organization_id`, `product_id`, `quantity` (negative for sales), `type` ("SALE"), `reference` (`POS-<sale_id>`), `created_at`
*   `journal_entries` & `journal_lines`: Double-entry accounting registers.

---

## 2. Service & API Layers
*   **Service Class:** `SalesService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **API Router:** [backend/app/api/v1/sales.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/sales.py)
*   **Routes:**
    *   `GET /api/v1/sales` -> `list_sales(auth)`
    *   `POST /api/v1/sales` -> `record_sale(body: SaleCreateIn, auth)`
    *   `GET /api/v1/sales/discount-requests` -> `list_discounts(auth)`
    *   `POST /api/v1/sales/discount-requests/{request_id}/approve` -> `approve_discount(request_id, auth)`

---

## 3. Workflow Trace: Creation to Completion

```mermaid
sequenceDiagram
    autonumber
    actor Staff as Sales User
    participant Page as SalesPage (UI)
    participant API as sales.py (API Router)
    participant SVC as SalesService (Backend)
    participant DB as Database
    participant ACC as AccountsService (GL)

    Staff->>Page: Submit sale form (product, quantity, price)
    Page->>API: POST /api/v1/sales
    API->>SVC: create_sale(product_id, quantity, price, created_by)
    Note over SVC: Fetch product info & type
    alt Price < original list price
        Note over SVC: Check discount permission
        alt Discount pct > Allowed limit
            SVC->>DB: Save DiscountRequestRow (status: pending)
            SVC-->>API: Return pending discount request details
            API-->>Page: Show "Pending Approval" status
        end
    end
    
    Note over SVC: Lock ProductRow with SELECT FOR UPDATE
    SVC->>DB: Decrement ProductRow.stock (if storable)
    SVC->>DB: Insert InventoryMovementRow (type: "SALE", ref: "POS-<id>")
    SVC->>DB: Insert SaleRow
    SVC->>ACC: post_sale_journal(sale)
    alt GL journal posting fails
        ACC-->>SVC: Return False
        SVC->>DB: Revert ProductRow.stock (restore qty)
        SVC->>DB: Delete SaleRow
        Note over SVC: Rollback Transaction (Fail-Closed)
        SVC-->>API: Raise ValueError
        API-->>Page: Return error "Sale GL post failed; rolled back"
    else GL journal posting succeeds
        ACC->>DB: Save JournalEntryRow & 4 JournalLineRow records
        SVC-->>API: Return Sale object
        API-->>Page: Show "Sale recorded successfully"
    end
```

---

## 4. System Integrations
*   **Inventory Integration:** Stock decrement only occurs for products whose `product_type` is `"storable"`. Service writes to `ProductRow.stock` and creates `InventoryMovementRow` record.
*   **Ledger Integration:** Handled via `AccountsService.post_sale_journal`. Books:
    *   **Dr** Account `1000` (Cash received) - Sale price total
    *   **Cr** Account `4000` (Sales revenue) - Sale price total
    *   **Dr** Account `5000` (COGS) - Product unit cost total
    *   **Cr** Account `1200` (Inventory asset) - Product unit cost total
*   **Dashboard Integration:** Aggregates and counts are populated in the dashboard via `SalesService._sales_aggregates` (accessed by `GET /api/v1/dashboard`).
*   **Reporting Integration:** Daily sales data and breakdown structures are loaded via [services/business_reports.py](file:///E:/deskreen-master/zenith_v5/services/business_reports.py) `BusinessReportService.generate_daily_sales_report` and `generate_sales_by_product_report`.
