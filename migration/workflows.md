# Phase 1 — Workflows (Flet Reference)

Preserve these journeys exactly in React + FastAPI. Labels, order of steps, and permission gates must match.

---

## 1. Authentication & workspace

```
Landing
  ├─ Sign In → Login → (MFA if required) → has workspace?
  │                                      ├─ Yes → App (Dashboard)
  │                                      └─ No  → Onboarding → App
  └─ Start Free Trial → Register → Onboarding → App
```

| Step | Service / rule |
|------|----------------|
| Register | `AuthService.register`; public registration flag |
| Login | Rate limit; bcrypt; MFA TOTP; membership session |
| Onboarding | `create_workspace` / `save_profile` |
| Switch org | `switch_organization` → reload shell with membership role |
| Logout | Clear session → Landing |

---

## 2. Inventory

1. Open Inventory (module `inventory`)  
2. Add product (name, sell, cost, stock, min)  
3. List / edit stock  
4. Optional: request transfer to another workspace  
5. Destination manager/admin approves → stock moves  

---

## 3. Sales

1. Open Sales  
2. Select product, qty, optional unit price  
3. Record sale → stock decrement; optional GL post  
4. If discount needed → discount request → Manager approval  
5. Quick links → CRM / Accounts when permitted  

Restaurant cashier path: same sales module with restaurant context affordances.

---

## 4. Expenses

1. Open Expenses  
2. Title, amount, category  
3. Submit → limit enforcement (`ExpenseLimitService`)  
4. Appears on dashboard / finance aggregates  

---

## 5. Invoicing

1. Open Invoices → create draft  
2. Add lines (products / custom)  
3. VAT + discount  
4. Confirm → optional PDF (sync or job)  
5. Mark paid / cancel  

---

## 6. Accounts (GL)

1. Chart of Accounts bootstrap / add accounts  
2. Journal entries (balanced lines)  
3. Bills (AP) → pay  
4. Bank accounts + transactions → reconcile  
5. Budgets / assets  
6. Reports / Owe & Owed with view presets (Analyst, Audit, Manager, Executive)  
7. Expense claims + account documents tabs  

---

## 7. CRM (JSON store)

1. Contacts CRUD  
2. Pipeline stages: new → qualified → proposal → negotiation → won/lost  
3. Activities log  
4. Optional report export  

---

## 8. HR

1. Departments → Employees → Contracts  
2. Attendance / Leave (request → approve)  
3. Payroll run → payslips  
4. Recruitment (jobs + applicants)  
5. Appraisals  
6. Expense claims (HR view)  

---

## 9. Claims (self-service)

1. My Claims → submit draft  
2. Routing rules (`ClaimRoutingService`) → approver  
3. Manager/Accounts/HR approve/reject  
4. Approved may feed expenses / payroll follow-up  

---

## 10. Documents

1. Upload staff document (picker / direct upload pipeline)  
2. Choose recipient role  
3. Inbox receive → ack / archive  
4. Letter templates (HR)  

---

## 11. Manager Ops

1. View queue (discounts, transfers, claims, leave)  
2. Filter by kind / priority / owner  
3. Approve / reject (rejection reason required where applicable)  
4. Review low stock, overdue invoices, staffing watch  
5. Shift handover note + checklist  
6. Embedded business reports  

---

## 12. Restaurant Ops

1. Configure tables + branding + day menu  
2. Generate signed QR → public menu  
3. Guest order → kitchen / tickets  
4. Settle → sales / invoice linkage  
5. Staff roles: cashier / waiter / kitchen  

---

## 13. Admin Portal

1. Workspace profile (name, type, currency, VAT, TZ)  
2. Company logo upload → invoices/docs  
3. Business details + Branding Studio (admin)  
4. User management / expense limits / claim routing  
5. Security: change password, MFA enroll/disable  
6. Business reports (also via Manager)  

---

## 14. Uploads & jobs

1. Create upload session (authenticated)  
2. PUT bytes / local ingest  
3. Process inline (SQLite) or worker (Postgres jobs)  
4. Virus scan optional; logo resize; quota  

---

## 15. Audit

Sensitive actions → `audit_logs` with `organization_id`, `user_id`, action, details, IP when available.

---

## Workflow test matrix (Phase 7)

| ID | Journey | Pass criteria |
|----|---------|---------------|
| W1 | Register → onboard → dashboard | Same screens/order as Flet |
| W2 | Login + MFA | MFA field appears only when required |
| W3 | Org switch | Role/modules update without redesign |
| W4 | Sale + stock | Stock decrements; dashboard updates |
| W5 | Invoice PDF | File downloadable |
| W6 | Claim approve | Status transitions match Flet |
| W7 | Restaurant QR order | Public page + kitchen visibility |
| W8 | Logo upload | Preview visible in Admin Portal |
