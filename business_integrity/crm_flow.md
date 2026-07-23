# CRM Workflow Business Process Integrity

## 1. Workflow Map
*   **Source Transaction:** Creating a customer contact card (`POST /api/v1/crm/contacts`).
*   **Kanban Sales Pipeline:**
    *   Creates opportunities (`POST /api/v1/crm/opportunities`) linked to contacts.
    *   Progresses opportunities through 6 stages: `new` (lead) → `qualified` → `proposal` → `negotiation` → `won` → `lost`.
    *   Schedules tasks and logs activities (`POST /api/v1/crm/activities`) linked to opportunities.
*   **Database Tables Affected:**
    *   `crm_contacts`
    *   `crm_opportunities`
    *   `crm_activities`
    *   `crm_presets`, `crm_view_variants`
*   **Services Called:**
    *   `CRMService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **Journals Posted:** None.
*   **Inventory Movements:** None.
*   **CRM Updates:** Tracks pipeline deal valuations, won deals totals, and overdue activities count.
*   **Dashboard Updates:** Updates pipeline deal valuation metrics on the CRM dashboard tab.
*   **Reports Affected:** CRM Export Grid (Excel, Word, PowerPoint, and CSV).

---

## 2. Integration Status & Analysis

### Connected Modules
*   **CRM → Invoices:** Invoices link to CRM contacts via `customer_id`. The backend validates contact existence before saving draft invoices.

### Missing Connections
*   **CRM → Sales (POS Checkout):** POS sales recorded directly via `SalesService.create_sale()` have no parameters to link `customer_id`, preventing association of direct retail checkout sales with CRM contacts/leads.
*   **CRM Pipeline → Invoicing Automation:** Winning an opportunity does not generate a draft invoice, nor does creating or confirming an invoice update the opportunity stage to `"won"`. Pipeline stage transitions are entirely manual.

### Partial Connections
*   **Customer Profile Timeline:** `CRMService.get_customer_profile(contact_id)` compiles a timeline of customer invoices, payments, and sales. While it aggregates these records for display, it is read-only and does not write activity logs back to the contact timeline.

### Unused Tables
*   **`crm_presets` & `crm_view_variants`:** Records are saved to customize front-end grid layouts, but they are not integrated with back-end business rules.

### Unused Services
*   None.

### Orphaned Data Paths
*   **Isolated Opportunity Records:** Opportunities and activities live in isolated tables and do not feed customer transaction metrics, making them purely manual deal trackers.
