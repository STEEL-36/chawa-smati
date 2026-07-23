# CRM Technical Inventory

## 1. Database Tables
*   `crm_contacts`: Customer and lead contacts catalog.
    *   **Columns:** `id`, `organization_id`, `name`, `company`, `email`, `phone`, `created_at`, `created_by`
*   `crm_opportunities`: Sales pipelines opportunities tracker.
    *   **Columns:** `id`, `organization_id`, `title`, `contact_id` (FK `crm_contacts.id`), `value`, `stage` ("new", "qualified", "proposal", "negotiation", "won", "lost"), `expected_close`, `created_at`, `created_by`
*   `crm_activities`: Linked customer task management tracker.
    *   **Columns:** `id`, `organization_id`, `opportunity_id` (FK `crm_opportunities.id`), `type` ("todo", "call", "email", "meeting"), `summary`, `due_date`, `status` ("open", "done"), `created_at`, `created_by`
*   `crm_presets`: Saved reporting configurations.
    *   **Columns:** `id`, `organization_id`, `name`, `category` ("overview", "pipeline"), `range`, `format`
*   `crm_view_variants`: Saved Kanban/grid filter variations.
    *   **Columns:** `id`, `organization_id`, `name`, `stage`, `activity`

---

## 2. Services & APIs
*   **Service Class:** `CRMService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **API Router:** [backend/app/api/v1/crm.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/crm.py)
*   **Routes:**
    *   `GET /api/v1/crm` -> `get_crm(auth)` (Loads dashboard state)
    *   `GET /api/v1/crm/contacts/{contact_id}` -> `get_profile(contact_id, crm_service)`
    *   `POST /api/v1/crm/contacts` -> `create_contact(body: ContactIn)`
    *   `POST /api/v1/crm/opportunities` -> `create_opportunity(body: OpportunityIn)`
    *   `POST /api/v1/crm/activities` -> `create_activity(body: ActivityIn)`
    *   `POST /api/v1/crm/presets` -> `create_preset(body: CrmPresetIn)`
    *   `POST /api/v1/crm/variants` -> `create_variant(body: CrmViewVariantIn)`
    *   `GET /api/v1/crm/export` -> `export_crm(fmt: str)` (Downloads document exports)

---

## 3. CRM Mechanics

### Pipeline Stages
Opportunities progress through 6 standard pipeline stages:
1.  `new` (Lead)
2.  `qualified`
3.  `proposal`
4.  `negotiation`
5.  `won`
6.  `lost`

### KPI Computations
CRM dashboard features 4 key metrics calculated in `backend/app/api/v1/crm.py`:
*   **Contacts:** Total active contacts count.
*   **Pipeline Open:** Sum of `value` where stage is not `"won"` or `"lost"`.
*   **Won:** Sum of `value` where stage is `"won"`.
*   **Activities Due:** Count of incomplete activities (status is not `"done"`) where due date is `<= today`.

### Customer Profile Aggregation
The `CRMService.get_customer_profile(contact_id)` compiles a complete customer timeline across modules:
1.  Retrieves `CrmContactRow` details.
2.  Aggregates `InvoiceRow` history and payments from `InvoicePaymentRow`.
3.  Queries physical sales records in `SaleRow`.
4.  Derives outstanding AR balance, total purchases value, and last purchase date.

### Multi-Format Reporting Exports
The `GET /api/v1/crm/export` route extracts active opportunities and contacts, formats them as a tabular grid, and utilizes [utils/report_exports.py](file:///E:/deskreen-master/zenith_v5/utils/report_exports.py) to export as:
*   **Excel (`xlsx`):** `export_grid_excel_bytes()`
*   **Word (`docx`):** `export_docx_bytes()`
*   **PowerPoint (`pptx`):** `export_pptx_bytes()`
