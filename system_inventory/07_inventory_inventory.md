# Inventory Technical Inventory

## 1. Database Tables
*   `products`: Product definitions and stock balances.
    *   **Columns:** `id`, `organization_id`, `name`, `price`, `cost_price`, `stock`, `initial_stock`, `min_stock`, `product_type` ("storable", "service")
*   `inventory_movements`: Stock transaction audit history.
    *   **Columns:** `id`, `organization_id`, `product_id`, `quantity`, `type` ("OPENING_BALANCE", "ADJUSTMENT", "SALE", "TRANSFER_OUT", "TRANSFER_IN", "PURCHASE_RECEIPT"), `reference`
*   `inventory_transfers` (Legacy/Approved):
    *   **Columns:** `id`, `from_organization_id`, `to_organization_id`, `status` ("pending", "approved", "cancelled"), `note`, `created_by`, `created_at`
*   `inventory_transfer_lines` (Legacy/Approved):
    *   **Columns:** `id`, `transfer_id`, `from_product_id`, `product_name`, `quantity`, `unit_price`, `unit_cost_price`
*   `inventory_transfer_requests` (Token-based):
    *   **Columns:** `id`, `requesting_org_id`, `supplying_org_id`, `branch`, `status` ("draft", "requested", "dispatched", "received", "cancelled", "expired"), `transfer_mode` ("stock_transfer", "inter_business_sale"), `token`, `expires_at`, `token_used_at`, `notes`, `created_by`, `created_at`
*   `inventory_transfer_request_items` (Token-based):
    *   **Columns:** `id`, `request_id`, `product_name`, `requested_product_id`, `requested_quantity`, `dispatched_quantity`, `received_quantity`
*   `inventory_transfer_audit`:
    *   **Columns:** `id`, `request_id`, `organization_id`, `user_id`, `action`, `details`, `created_at`

---

## 2. Services & APIs
*   **Inventory Service:** `InventoryService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **Transfer Token Service:** `TransferTokenService` in [services/transfer_token_service.py](file:///E:/deskreen-master/zenith_v5/services/transfer_token_service.py)
*   **Inventory API Router:** [backend/app/api/v1/inventory.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/inventory.py)
*   **Routes:**
    *   `GET /api/v1/inventory` -> `list_products()`
    *   `POST /api/v1/inventory` -> `create_product()`
    *   `PATCH /api/v1/inventory/{product_id}` -> `update_product()`
    *   `DELETE /api/v1/inventory/{product_id}` -> `delete_product()`
    *   `POST /api/v1/inventory/transfers/request` -> `create_transfer_request()` (Token-based)
    *   `POST /api/v1/inventory/transfers/token` -> `generate_transfer_token()`
    *   `POST /api/v1/inventory/transfers/validate` -> `validate_transfer_token()`

---

## 3. Inventory Mechanics

### Product Catalog
Managed by `InventoryService` (`add_product`, `update_product`, `delete_product`). Support is split between `storable` physical items (subject to stock deduct rules) and `service` items (no stock counts).

### Stock Adjustments & Movements
Manual adjustments are logged via `set_stock(pid, absolute_qty)` or `update_stock(pid, delta)`. These write to `ProductRow.stock` and log an `InventoryMovementRow` with type `"ADJUSTMENT"`.

### Inter-Workspace Transfers (Legacy Approved)
*   Requester submits request using `request_inventory_transfer_to_workspace()`. Row status is set to `"pending"`.
*   Approver uses `approve_inventory_transfer()`. Decerements stock at source organization, logs `"TRANSFER_OUT"` movement. Increments stock at destination organization (creates product if missing), logs `"TRANSFER_IN"` movement.

### Inter-Workspace Transfers (Token-Based)
Implemented in [services/transfer_token_service.py](file:///E:/deskreen-master/zenith_v5/services/transfer_token_service.py):
1.  **Draft/Request Creation:** `create_stock_request()` inserts a request in state `"draft"`.
2.  **Token Generation:** `generate_token()` signs a cryptographic alphanumeric token and transitions status to `"requested"`.
3.  **Fulfillment/Dispatch:** The supplier validates the token via `validate_token()`, links their ID as `supplying_org_id`, dispatches stock via `dispatch_transfer()`, decerements stock, and posts a `"TRANSFER_OUT"` movement.
4.  **Receipt/Completion:** Recipient confirms arrival via `receive_transfer()`, increments stock, logs a `"TRANSFER_IN"` movement, and marks request as `"received"`.

---

## 4. Reports
*   **Low Stock Alert:** Evaluated via `InventoryService.get_low_stock()` (checks if `stock <= min_stock`).
*   **Inventory Valuation & Movements Report:** Handled in `BusinessReportService.generate_inventory_valuation_report` and `generate_inventory_movements_report` inside [services/business_reports.py](file:///E:/deskreen-master/zenith_v5/services/business_reports.py).
