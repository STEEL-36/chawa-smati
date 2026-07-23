# Complete System Map & Architecture

## 1. Directory Structure Taxonomy
```
zenith_v5/
├── backend/                  # FastAPI web server application
│   └── app/
│       ├── api/              # Controllers
│       │   └── v1/           # Tenant endpoints router
│       ├── auth/             # Tenant security rules and JWT decoders
│       ├── middleware/       # Tenant context and read-only enforcer
│       └── platform/         # Operator Command Center APIs
├── database/                 # Core relational schemas and migrations
│   ├── db.py                 # DeclarativeBase, pool, and hooks
│   ├── migrations.py         # Table creations, indices, and RLS policies
│   └── tenant_context.py     # Thread-safe ContextVar tenant ID
├── frontend/                 # React UI single page application (SPA)
│   └── src/
│       ├── components/       # Reusable layout UI widgets
│       ├── pages/            # View pages (SaaS operator & Tenant sections)
│       ├── routes/           # Protected routing and authorization gates
│       ├── services/         # Axios API connection layer
│       └── store/            # Zustand stores (Tenant & Operator auth)
├── services/                 # Backend business logic domain engines
│   ├── services.py           # Legacy core domain services container
│   ├── business_reports.py   # Analytical business reporting scripts
│   ├── department_reports.py # Department-scoped general ledger analytics
│   └── restaurant_service.py # Restaurant POS operations (loads JSON state)
└── utils/                    # Common helper utilities
    ├── cache.py              # Redis and thread-safe in-memory cache
    ├── report_exports.py     # Excel, Word, PPTX, and PDF file generators
    ├── security.py           # Login failure track, rate limits, rules check
    └── upload_service.py     # MinIO S3 object storage attachment manager
```

---

## 2. Complete System Component Architecture

```mermaid
graph TD
    subgraph Client Layer (React SPA)
        A[Browser UI] --> B[Zustand Stores]
        A --> C[Axios API Client]
    end

    subgraph API Gateways & Middlewares (FastAPI)
        C --> D[CORS & TenantContext Middleware]
        D --> E[Impersonation Enforcer Middleware]
        E --> F[Auth Dependency Resolver]
    end

    subgraph Core Domain Service Layer
        F --> G[AuthService]
        F --> H[PlatformAuthService]
        F --> I[InvoiceService]
        F --> J[SalesService]
        F --> K[InventoryService]
        F --> L[AccountsService]
        F --> M[RestaurantService]
        F --> N[CRMService]
        F --> O[HRService]
    end

    subgraph Background Processing Layer
        J --> P[JobService Queue]
        I --> P
        P --> Q[SQL background_jobs Queue]
        R[worker.py Runner] -->|Polls SKIP LOCKED| Q
        R -->|Processes| S[PDF & File upload Tasks]
    end

    subgraph Data & Storage Layer
        G & H & I & J & K & L & M & N & O --> T[(SQLAlchemy SessionLocal)]
        T -->|after_begin Hook| U[SET LOCAL app.current_org_id]
        U --> V[(PostgreSQL DB + RLS Policies)]
        M --> W[(Local uploads/*.json Storage)]
        S & O --> X[(MinIO S3 Object Storage)]
    end
```

---

## 3. Layer Boundaries & Data Flows

### HTTP Requests Lifecycle
1.  **Ingress:** Request hits FastAPI server. Middlewares (CORS, TenantContext, Impersonation) initialize context.
2.  **Authentication Dependency:** Dependency injection hydrates `AuthService` with active user roles, permissions, and organization ID from JWT claims.
3.  **Database Connection Hook:** SQLAlchemy transaction is opened. Event listener executes `SELECT set_config('app.current_org_id', :oid, true)` inside session context.
4.  **Row-Level Security:** PostgreSQL engine filters select/insert statements using session settings. No tenant can view another's rows.
5.  **Service Processing:** Services execute business logic, record database changes, and commit transactions.
6.  **Cleanup:** Middleware catches response, clears `ContextVar` tenant context, and returns output.
