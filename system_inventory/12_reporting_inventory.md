# Reporting Technical Inventory

## 1. Database Tables & Persistent Scopes
*   `report_runs`: Tracking logs of generated business reports.
    *   **Columns:** `id`, `organization_id`, `generated_by` (FK `users.id`), `run_uuid`, `report_family`, `report_type`, `export_format`, `report_name`, `workspace_name`, `department_name`, `filters_json`, `summary_json`, `row_count`, `file_name`, `generated_at`
*   `report_records`: Granular raw records inside a report.
    *   **Columns:** `id`, `report_run_id` (FK `report_runs.id`), `row_index`, `report_family`, `report_type`, `source_module`, `record_type`, `record_id`, `reference`, `event_timestamp`, `event_date`, `due_date`, `period_label`, `actor_user_id`, `actor_name`, `owner_name`, `status`, `category`, `currency`, `amount`, `quantity`, `qty_in_stock`, `initial_stock`, `min_stock`, `debit_total`, `credit_total`, `metric_value`, `item_name`, `customer_name`, `vendor_name`, `employee_name`, `document_title`, `opportunity_title`, `contact_name`, `notes`, `payload_json`

---

## 2. Services & APIs
*   **Core Reporting Service:** `ReportingService` in [services/reporting.py](file:///E:/deskreen-master/zenith_v5/services/reporting.py)
*   **Business Reports Service:** `BusinessReportService` in [services/business_reports.py](file:///E:/deskreen-master/zenith_v5/services/business_reports.py)
*   **Department Reports Service:** `DepartmentReportService` in [services/department_reports.py](file:///E:/deskreen-master/zenith_v5/services/department_reports.py)
*   **Reports API Router:** [backend/app/api/v1/reports.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/reports.py)
*   **Routes:**
    *   `GET /api/v1/reports` -> `list_runs()`
    *   `POST /api/v1/reports/persist` -> `persist_report(body: ReportPersistIn)`
    *   `POST /api/v1/reports/generate` -> `generate_live_report(body: ReportGenerateIn)`
    *   `POST /api/v1/reports/business` -> `generate_business_report(body: BusinessReportIn)`
    *   `GET /api/v1/reports/runs/{run_id}/download` -> `download_run_file(run_id, fmt: str)`

---

## 3. Reporting Mechanics & Format Engines

### Report Schema Canonization
All reports pass through `canonical_report_row(**kwargs)` in [services/reporting.py](file:///E:/deskreen-master/zenith_v5/services/reporting.py) which strictly binds them to `CANONICAL_REPORT_HEADERS`. This ensures data formats are normalized across different business modules before they are saved to the database.

### Multi-Format Export Generator
Document bytes are created using [utils/report_exports.py](file:///E:/deskreen-master/zenith_v5/utils/report_exports.py):
*   **Excel (`xlsx`):** Powered by `openpyxl`. Generates formatted sheet rows with a bold top header.
*   **Word (`docx`):** Powered by `python-docx`. Creates a document with a top-level heading and a styled table listing all canonical columns.
*   **PowerPoint (`pptx`):** Powered by `python-pptx`. Emits presentation slides containing text summaries and key metrics.
*   **PDF (`pdf`):** Powered by `ReportLab` (v4/v5). Emits documents built via Flowables (`SimpleDocTemplate`, `Table`, `TableStyle`, `Paragraph`, `Spacer`) utilizing Hex colors matching the workspace branding configuration.
*   **CSV (`csv`):** Standard library `csv.writer` generating UTF-8-BOM encoded text streams.
