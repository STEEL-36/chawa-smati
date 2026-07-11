# Missing Integrations — Integration Audit

**Date:** 2026-07-10  
**Rule:** Listed only if expected ERP cross-module behavior is absent or incorrect in the React/API stack.

---

## By requested interaction path

### CRM → Sales
| Missing | Class |
|---------|-------|
| Convert opportunity → `create_sale` | P1 |
| Shared customer/product link from CRM contact | P1 |
| CRM stage change hooks | P1 |
| Invalidate sales/dashboard after convert | P2 |

### CRM → Invoices
| Missing | Class |
|---------|-------|
| Convert deal → `create_invoice` + lines | P1 |
| Prefill customer_name/email from contact | P1 |
| CRM id stored on invoice for traceability | P1 |

### CRM → Accounts
| Missing | Class |
|---------|-------|
| Pipeline value → AR or deferred revenue | P1 |
| CRM in report families / manager exports | P2 |

### Inventory → Sales
| Missing | Class |
|---------|-------|
| (Core read path exists) | — |
| After stock edit, sales form product cache refresh | P2 |
| Absolute stock API (currently delta misuse) | P0 |

### Inventory → Invoices
| Missing | Class |
|---------|-------|
| Validate `product_id` belongs to org | P1 |
| Stock availability check on add_line / confirm | P1 |
| Decrement stock on confirm (or explicit policy) | P1 |
| Price default from product on add_line consistency | P2 |

### Inventory → Restaurant
| Missing | Class |
|---------|-------|
| Settlement uses `inventory_product_id` | P0 |
| Fail settlement when sale/stock fails | P0 |
| Sync menu price from inventory when linked | P2 |
| Invalidate restaurant after inventory stock change | P2 |

### Sales → Inventory
| Missing | Class |
|---------|-------|
| (Decrement exists) | — |
| Single DB transaction with SaleRow | P0 |
| Frontend invalidate `inventory` after sale | P2 |

### Sales → Accounts
| Missing | Class |
|---------|-------|
| Inject `AccountsService` into API `SalesService` | P0 |
| Restaurant sales factory also needs accounts | P0 |
| Surface journal errors instead of silent skip | P1 |

### Sales → Reports
| Missing | Class |
|---------|-------|
| Push/invalidate report runs after sale | P2 |
| Ensure finance reports that use GL include API sales (depends on GL wire) | P0 |

### Invoices → Accounts
| Missing | Class |
|---------|-------|
| Confirm → AR / revenue / VAT journals | P0 |
| Paid → cash vs AR clearing | P0 |
| Cancel → reversing entries | P1 |
| Server-side AR aging API (replace client Draft-inclusive aggregate) | P0 |

### Invoices → Reports
| Missing | Class |
|---------|-------|
| Invalidate reports / dashboard on confirm/paid | P2 |
| Invoice family consistency with GL | P1 |

### Expenses → Accounts
| Missing | Class |
|---------|-------|
| `post_expense_journal` (or equivalent) on add | P1 |
| Bind `FinanceService` into Accounts P&L on API | P1 |
| Bill/expense dual-entry consistency | P1 |

### Expenses → Reports
| Missing | Class |
|---------|-------|
| Invalidate dashboard/reports after expense | P2 |

### HR → Reports
| Missing | Class |
|---------|-------|
| Payroll → expense and/or GL | P1 |
| Predictor use payroll runs (or document salary-based formula) | P1 |
| HR report family / export | P2 |
| Invalidate dashboard after salary/payroll change | P2 |

### Documents → authorized modules
| Missing | Class |
|---------|-------|
| Unified document index (staff + accounts + invoice PDFs) | P1 |
| Attach doc to invoice/expense/HR entity | P1 |
| ACL propagation beyond module gate | P2 |

### Settings → entire application
| Missing | Class |
|---------|-------|
| Invoice PDF API loads branding + logo | P1 |
| Invalidate restaurant/public menu queries on branding | P2 |
| Global theme tokens from branding accent (if product expects it) | P3 |
| Currency/VAT from profile applied consistently to all money UIs | P2 |

### Users → Permissions → Nav → APIs
| Missing | Class |
|---------|-------|
| (Core path present) | — |
| Force session refresh on role change | P2 |
| Reports access for accountant (or document manager-only) | P2 |
| Restaurant sub-permissions enforced on API | P2 |

### Tenants → isolation
| Missing | Class |
|---------|-------|
| Invoice line product org validation | P1 |
| Documented SQLite vs Postgres RLS difference | P3 |
| CRM/Restaurant file backup in backup docs (ops) | P3 |

---

## Cross-cutting missing infrastructure

| Capability | Status | Class |
|------------|--------|-------|
| Domain event bus / outbox | Absent | P1 (enabler) |
| Post-commit module hooks | Absent | P1 |
| Shared React Query invalidation helper | Absent | P2 |
| Idempotent journal references for sales/invoices | Partial (sale journal has ref; unused on API) | P0/P1 |
| Real-time sync (WS) | Absent | P3 unless product requires live multi-user |

---

## Explicit non-gaps (present)

- Sales stock check before decrement  
- Org id on sale/expense/invoice headers  
- Nav + API module RBAC  
- Dashboard/finance summary can read sales + expenses + HR salaries when queried  
- Reports generate read-time snapshots from operational tables (where families exist)  
- Invoice PDF can register Accounts document row  
