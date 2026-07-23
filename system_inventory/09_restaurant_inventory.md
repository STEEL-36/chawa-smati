# Restaurant POS Technical Inventory

## 1. Database Tables & Persistent Storage
*   **JSON-based persistent state database:**
    *   **File Location:** `uploads/restaurant_ops_org_{org_id}.json`
    *   **Schema Fields:**
        *   `tables`: Array of tables containing `id`, `name`, `seats`, `zone`, `status` ("vacant", "occupied", "cleaning"), `updated_at`
        *   `tickets`: Kitchen order tickets (KOT) array containing `id`, `table_id`, `product_id`, `product_name`, `quantity`, `unit_price`, `status` ("pending", "ready", "served"), `sale_id`, `invoice_id`, `invoiced` (boolean), `token`, `note`
        *   `client_orders`: Public QR-placed orders array containing `id`, `token`, `table_id`, `status` ("placed", "accepted", "served"), `items`, `created_at`
        *   `day_menu`: Contains today's date and the list of `product_ids` available on the restaurant menu
        *   `invoice_by_table`: Dictionary mapping `table_id` to active `invoice_id`
        *   `settlement_tickets`: Cashier settlement queue records containing `id`, `table_id`, `payment_method`, `status` ("pending", "approved"), `handoff_stage`, `approved_at`, `approved_by`
        *   `served_items`: Association maps linking restaurant menu items to `products.id` catalog products.

---

## 2. Services & APIs
*   **Service Class:** `RestaurantService` in [services/restaurant_service.py](file:///E:/deskreen-master/zenith_v5/services/restaurant_service.py)
*   **Restaurant API Router:** [backend/app/api/v1/restaurant.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/restaurant.py)
*   **Routes:**
    *   `GET /api/v1/restaurant/tables` -> `get_tables()`
    *   `POST /api/v1/restaurant/tables` -> `create_table()`
    *   `POST /api/v1/restaurant/orders/staff` -> `place_staff_order()`
    *   `POST /api/v1/restaurant/tickets/{ticket_id}/post-sale` -> `post_ticket_sale(ticket_id)`
    *   `POST /api/v1/restaurant/settlements` -> `create_settlement_ticket()`
    *   `POST /api/v1/restaurant/settlements/{ticket_id}/approve` -> `approve_settlement(ticket_id)`
    *   `GET /api/v1/restaurant/shift-report` -> `get_shift_report()`
    *   `GET /api/v1/restaurant/menu` -> `get_day_menu_items()`
    *   `POST /api/v1/restaurant/menu` -> `add_to_day_menu()`
    *   `DELETE /api/v1/restaurant/menu` -> `clear_day_menu()`

---

## 3. Workflow & System Integrations

### Order Placement
Orders are placed either by staff (`place_staff_order`) or by customers scanning table QR codes (`/menu/{orgId}/{tableSlug}`). When placed, it writes to `tickets` and `client_orders` arrays in the JSON file.

### Serving & Sales Generation
When kitchen staff marks a ticket as served, they call `post_ticket_sale(ticket_id)`. This:
1.  Resolves if the restaurant item is mapped to an inventory product.
2.  If mapped, calls `SalesService.create_sale()` which decrements physical stock and posts standard sales journal entries.
3.  Calls `_ensure_draft_invoice_for_table()` to check/create a draft invoice in `invoices` table.
4.  Appends the item as a line on the draft invoice using `InvoiceService.add_line()`.

### Settlement & Invoice Generation
When the cashier completes table checkout, they call `approve_settlement(ticket_id)` which:
1.  Fulfill any remaining un-posted kitchen tickets to `SalesService.create_sale()`.
2.  Queries `_sync_table_invoice_lines` to ensure all items are on the draft invoice in the SQL database.
3.  Calls `InvoiceService.confirm(invoice_id, post_journals=False)`.
4.  Calls `InvoiceService.mark_paid(invoice_id, post_journals=False)`.
    *   **Double-Booking Protection:** `post_journals=False` is set during invoice confirmation and receipt, since sales records have already booked cash receipts, inventory value, and COGS journal entries. Nginx/database logs verify that these actions bypass duplicate ledger entries.
5.  Clears active tickets for the table and sets status to `"cleaning"`.
