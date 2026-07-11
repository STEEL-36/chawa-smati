# Data Flow Map — Integration Audit

**Date:** 2026-07-10  
**Stack:** FastAPI + React + PostgreSQL (`zenith_v5`)

---

## 1. Happy-path flows that work (with caveats)

```mermaid
flowchart LR
  INV[Inventory Product] -->|get_by_id| SALE[Sales.create_sale]
  SALE -->|update_stock -qty| INV
  SALE -->|SaleRow insert| DB[(Postgres)]
  SALE -.->|post_sale_journal IF accounts injected| GL[Accounts journals]
  FIN[FinanceService.summary] -->|reads| SALE
  FIN -->|reads| EXP[Expenses]
  FIN -->|salaries| HR[HR employees]
  RPT[Reports generate] -->|read snapshot| DB
```

**Caveat:** On the React/API path, the dashed GL edge is **never connected** (`deps.get_sales_service` omits `accounts`).

---

## 2. CRM (isolated)

```mermaid
flowchart LR
  UI[CrmPage] --> API[PUT/POST /crm/*]
  API --> FILE[crm_org_N.json]
  FILE -.->|no edge| SALE
  FILE -.->|no edge| INV_INV[Invoices]
  FILE -.->|no edge| ACC[Accounts]
```

**Trigger:** contact / opportunity / activity CRUD  
**Downstream expected:** customer, sale, invoice, AR  
**Downstream actual:** JSON only  

---

## 3. Sales → Inventory → Accounts (intended vs API)

```mermaid
flowchart TD
  POST["POST /sales"] --> CS[SalesService.create_sale]
  CS --> CHK{stock OK?}
  CHK -->|no| ERR[ValueError]
  CHK -->|yes| US[Inventory.update_stock -qty]
  US --> ROW[Insert SaleRow]
  ROW --> GL{_acc set?}
  GL -->|Flet yes| PJ[post_sale_journal]
  GL -->|API no| SKIP[No journal]
  PJ --> COA[Cash / Sales / COGS / Inventory]
```

| Step | Expected | Actual (API) |
|------|----------|--------------|
| Stock decrement | Yes | Yes |
| Sale row | Yes | Yes |
| GL journal | Yes | **No** |
| Atomic stock+sale | Yes | **No** (two sessions) |
| Frontend refresh inventory/dashboard/accounts | Yes | **No** (only `["sales"]`) |

---

## 4. Inventory stock set (broken semantics)

```mermaid
flowchart LR
  UI["Inventory UI: set stock = N"] --> API["PATCH .../stock?stock=N"]
  API --> US["update_stock(pid, delta=N)"]
  US --> MATH["new = old + N"]
```

| Expected | Actual |
|----------|--------|
| Absolute set to N | Treated as **delta** → doubles when N equals current |

---

## 5. Restaurant settlement (broken product id)

```mermaid
flowchart TD
  MENU[Menu / served item] -->|optional inventory_product_id| LINK[Link field]
  ORDER[QR / ticket line] -->|product_id = menu item id| TK[Ticket]
  APPR[approve_settlement] -->|create_sale tk.product_id| SALE
  LINK -.->|NOT used in approve_settlement| SALE
  SALE -->|ValueError swallowed| OK[Ticket still approved]
```

Flet UI resolves `inventory_product_id` before sale; React service path does not.

---

## 6. Invoices → Accounts / Inventory

```mermaid
flowchart LR
  CONF[invoice.confirm] --> ST[status=Confirmed]
  PAID[mark_paid] --> ST2[status=Paid]
  ST -.->|missing| GL[AR journal]
  ST -.->|missing| INV[Stock decrement]
  PDF[export PDF] --> DOC[Accounts DocumentRow]
  OWE[fetchOweOwedSummary] -->|client filter| INVROWS[All non-paid invoices incl Draft]
```

---

## 7. Expenses / HR → Finance views

```mermaid
flowchart TD
  EXP[add_expense] --> ER[ExpenseRow]
  ER -.->|missing| EJ[Expense journal]
  PAY[create_payroll] --> PS[Payslips]
  PAY -.->|missing| EJ
  DASH[Dashboard summary] -->|MTD expenses + salaries| PRED[Profit predictor]
  ACCPL[Accounts P&L] -->|if no finance bind| GLONLY[GL accounts only]
```

---

## 8. Settings / Documents / Permissions

```mermaid
flowchart LR
  BR[Branding PUT] -->|if restaurant type| REST[Restaurant JSON branding]
  BR -.->|API PDF ignores| PDF[Invoice PDF]
  STAFF[Staff documents] --> SD[StaffDocumentRow]
  ACCDOC[Invoice PDF / account docs] --> AD[DocumentRow]
  SD -.->|no shared index| AD
  ROLE[Member role] --> AM[allowed_modules]
  AM --> NAV[Sidebar]
  AM --> API[require_module]
```

---

## 9. Frontend invalidation map (actual)

| Mutation | Invalidates | Does not invalidate |
|----------|-------------|---------------------|
| Sale / discount | `sales` (+ `restaurant` on settle) | `inventory`, `accounts`, `dashboard`, `reports` |
| Invoice CRUD/status | `invoices` | `accounts`, `dashboard`, `reports`, `documents` |
| Expense | `expenses` | `dashboard`, `accounts`, `reports` |
| Inventory | `inventory` | `sales`, `restaurant`, `dashboard` |
| HR / payroll | `hr` | `dashboard` |
| CRM | `crm` | — |
| Documents | `documents` | accounts docs |
| Settings | `settings` | restaurant, invoice consumers |

---

## 10. Synchronization model

| Mechanism | Present? |
|-----------|----------|
| Domain event bus | **No** |
| Post-commit hooks for modules | **No** |
| Inline service calls | **Yes** (sales→stock; optional sales→GL) |
| Read-time aggregation | **Yes** (dashboard, reports, client AR) |
| Real-time / websocket | **No** |
| Cache layer invalidation | React Query only (narrow keys) |
