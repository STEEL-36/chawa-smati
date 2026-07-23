# React Frontend Scalability Audit

This audit evaluates the frontend React codebase (`frontend/src/`) for its readiness to handle 5,000+ businesses and 50,000+ concurrent users.

---

## 1. Component Failures Under 10k+ Records (Missing Virtualization)

* **Evidence:** [frontend/src/components/DataTable.tsx L73-90](file:///E:/deskreen-master/zenith_v5/frontend/src/components/DataTable.tsx#L73-90)
* **Code:**
  ```tsx
  rows.map((row, idx) => (
    <TableRow key={row.id ?? idx} hover>
      {columns.map((col) => (
        <TableCell key={col.id} align={col.align || "left"}>
          {col.render ? col.render(row) : String((row as Record<string, unknown>)[col.id] ?? "")}
        </TableCell>
      ))}
    </TableRow>
  ))
  ```
* **Bottleneck:** The system does not use any DOM virtualization (e.g. `react-window` or `@tanstack/react-virtual`). If a list contains 10,000 rows (such as general ledger lines on `AccountsPage.tsx` or inventory list on `InventoryPage.tsx`), it maps all rows directly to DOM elements. This will result in thousands of elements in the DOM tree, causing browser UI thread freezes and tab crashes.

---

## 2. TanStack React Query Cache and Invalidation Storms

* **Vulnerability 1: Eager JSON Loading without pagination**
  * **Evidence:** [frontend/src/pages/CrmPage.tsx L41](file:///E:/deskreen-master/zenith_v5/frontend/src/pages/CrmPage.tsx#L41)
  * **Code:**
    `const { data, isLoading } = useQuery({ queryKey: ["crm"], queryFn: fetchCrm });`
  * **Impact:** Loads the entire CRM database (all contacts, activities, opportunities) for a tenant into client-side browser memory. Under scale, this cache will consume hundreds of megabytes of RAM.
* **Vulnerability 2: Broad Invalidation Storms**
  * **Evidence:** [frontend/src/pages/CrmPage.tsx L62](file:///E:/deskreen-master/zenith_v5/frontend/src/pages/CrmPage.tsx#L62)
  * **Code:**
    `const invalidate = () => qc.invalidateQueries({ queryKey: ["crm"] });`
  * **Impact:** Every CRUD mutation (e.g. adding a contact or completing a task) invalidates the root `["crm"]` key. This triggers a full re-fetch of the massive JSON dataset, creating excessive API payloads and I/O pressure on the backend.

---

## 3. Bundle Bloat & Lack of Code Splitting (Eager Imports)

* **Evidence:** [frontend/src/routes/index.tsx L1-44](file:///E:/deskreen-master/zenith_v5/frontend/src/routes/index.tsx#L1-44)
* **Vulnerability:** Eagerly imports all 40+ view files (including platform management, analytical logs, backup layouts, and public menus).
* **Impact:** No dynamic route-level splitting (`React.lazy` or `Suspense`) is implemented. The final production JS bundle contains every component, meaning clients download all features upfront. This increases initial page load times and memory usage on devices.
