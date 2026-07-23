# HR & Payroll Technical Inventory

## 1. Database Tables
*   `departments`: Core organization units.
    *   **Columns:** `id`, `organization_id`, `name`, `manager_id`, `budget`
*   `employees`: Staff information catalog.
    *   **Columns:** `id`, `organization_id`, `user_id` (FK `users.id`, optional), `first_name`, `last_name`, `email`, `phone`, `department_id` (FK `departments.id`), `job_title`, `hire_date`, `salary`, `status` ("active", "terminated")
*   `contracts`: Employment legal terms.
    *   **Columns:** `id`, `organization_id`, `employee_id` (FK `employees.id`), `type` ("full-time", "part-time", "contractor"), `start_date`, `end_date`, `salary`, `notes`
*   `attendances`: Staff daily check-in logs.
    *   **Columns:** `id`, `organization_id`, `employee_id` (FK `employees.id`), `date`, `check_in`, `check_out`, `status` ("present", "absent", "late", "half-day"), `notes`
*   `leave_types`: Configurable leave buckets.
    *   **Columns:** `id`, `organization_id`, `name`, `days_allowed`
*   `leave_requests`: Leave applications pipeline.
    *   **Columns:** `id`, `organization_id`, `employee_id` (FK `employees.id`), `leave_type_id` (FK `leave_types.id`), `start_date`, `end_date`, `status` ("pending", "approved", "rejected"), `reason`
*   `payroll_runs`: Aggregated monthly or weekly payouts.
    *   **Columns:** `id`, `organization_id`, `period` (e.g. `"2026-07"`), `status` ("draft", "approved"), `total_gross`, `total_net`, `created_at`
*   `payslips`: Single employee payslip details.
    *   **Columns:** `id`, `payroll_run_id` (FK `payroll_runs.id`), `employee_id` (FK `employees.id`), `gross_salary`, `allowances`, `deductions`, `net_salary`
*   `job_postings`: Recruitment postings.
    *   **Columns:** `id`, `organization_id`, `title`, `description`, `requirements`, `department_id` (FK `departments.id`), `status` ("open", "closed"), `created_at`
*   `applicants`: Candidate tracking.
    *   **Columns:** `id`, `organization_id`, `job_posting_id` (FK `job_postings.id`), `name`, `email`, `phone`, `stage` ("applied", "interview", "offered", "hired", "rejected"), `notes`, `created_at`
*   `appraisals`: Performance appraisal reports.
    *   **Columns:** `id`, `organization_id`, `employee_id` (FK `employees.id`), `period`, `score`, `feedback`, `created_at`
*   `expense_claims`: Personal claims / reimbursements.
    *   **Columns:** `id`, `organization_id`, `employee_id` (FK `employees.id`), `title`, `amount`, `category`, `claim_date`, `status` ("pending", "approved", "rejected"), `receipt_note`, `approved_by`

---

## 2. Services & APIs
*   **HR Service:** `HRService` in [services/services.py](file:///E:/deskreen-master/zenith_v5/services/services.py)
*   **HR API Router:** [backend/app/api/v1/hr.py](file:///E:/deskreen-master/zenith_v5/backend/app/api/v1/hr.py)
*   **Routes:**
    *   `POST /api/v1/hr/departments` -> `create_department()`
    *   `POST /api/v1/hr/employees` -> `create_employee()`
    *   `POST /api/v1/hr/contracts` -> `create_contract()`
    *   `POST /api/v1/hr/attendance` -> `log_attendance()`
    *   `POST /api/v1/hr/leaves` -> `apply_leave()`
    *   `POST /api/v1/hr/payroll` -> `run_payroll()`
    *   `POST /api/v1/hr/job-postings` -> `create_job_posting()`
    *   `POST /api/v1/hr/applicants` -> `create_applicant()`
    *   `POST /api/v1/hr/appraisals` -> `create_appraisal()`
    *   `POST /api/v1/hr/claims` -> `create_claim()`

---

## 3. Workflow Mechanics

### Leave Request Lifecycle
1.  Employee submits request via `add_leave_request(employee_id, leave_type_id, start_date, end_date, reason)`. Initial status `"pending"`.
2.  Manager reviews and calls `approve_leave_request(request_id)` or `reject_leave_request(request_id)`.

### Payroll & Payslip Execution
1.  Admin initiates run via `create_payroll_run(period)`.
2.  Backend fetches all active employees, reads their active `salary` from `employees` or `contracts`, computes allowances/deductions, and inserts matching `PayslipRow` records in `"draft"`.
3.  Admin validates and calls `approve_payroll_run(run_id)`. Transitions status to `"approved"`.
4.  *Ledger posting is automatically triggered upon approval (posting payroll expense to General Ledger).*

### Reimbursement Claims
Staff submits expense claims (`add_expense_claim`). If amount exceeds the limit threshold configured in `ExpenseLimitService`, it triggers manager review. Approved claims are routed to payouts.
