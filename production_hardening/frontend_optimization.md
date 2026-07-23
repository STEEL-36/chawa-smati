# Production Hardening - Frontend Optimization Roadmap

This roadmap outlines frontend rendering optimizations, route code-splitting, and query caching improvements to support extensive client datasets.

---

## 1. DOM Table Virtualization

* **Current Problem:** React `DataTable.tsx` renders all list rows directly in the DOM tree.
* **Business Risk:** Browser tabs freeze and crash when displaying tables with 1,000+ items.
* **Priority:** **HIGH**
* **Required Change:** Implement `@tanstack/react-virtual` or `react-window` inside `DataTable.tsx` to render only visible elements within the viewport.
* **Dependencies:** None.
* **Expected Scalability Improvement:** Negligible browser memory overhead under lists of 100,000+ records.
* **Target Milestone:** **Phase 2 (100-500 tenants)**

---

## 2. Route Code-Splitting (Lazy Loading)

* **Current Problem:** All frontend views and pages are eagerly imported inside the main bundle router configuration.
* **Business Risk:** Large initial JS package bundle size slows down login and dashboard load times for mobile and slow network clients.
* **Priority:** **MEDIUM**
* **Required Change:** Replace eager imports in `frontend/src/routes/index.tsx` with dynamic imports (`React.lazy`) wrapped inside a React `Suspense` fallback spinner.
* **Dependencies:** React.
* **Expected Scalability Improvement:** Up to 80% reduction in initial JS bundle payload size.
* **Target Milestone:** **Phase 2 (100-500 tenants)**

---

## 3. CRM Eager JSON Data Loading & Cache Storms

* **Current Problem:** `/crm` API fetches all CRM contacts, activities, opportunities, and presets in a single large payload, and invalidations re-fetch the entire blob.
* **Business Risk:** Network bandwidth congestion and high memory usage in the browser.
* **Priority:** **MEDIUM**
* **Required Change:** Paginate CRM fetch requests by category and query parameters inside `CrmPage.tsx` and invalidate specific query keys (e.g. `["crm", "contacts"]`) instead of the root key.
* **Dependencies:** None.
* **Expected Scalability Improvement:** Network payload size reduced from megabytes to kilobytes.
* **Target Milestone:** **Phase 2 (100-500 tenants)**
