# UI Diff Report

**Audit type:** Verification only (no code changes)  
**Date:** 2026-07-10  
**Reference (Flet):** `d:\deskreen-master\deskreen-master\zenith_v5`  
**Target (React):** `E:\deskreen-master\zenith_v5`  

**Question 1 — Does React visually match Flet?**  
**Answer: Mostly, not fully.** Nav order, brand colors, and most module titles/tabs match. Several screens are simplified or relocated vs Flet. Side-by-side screenshots would still read as the same product for core ERP modules, but Landing and restaurant Sales are visibly different.

---

## Cross-cutting

| Area | Verdict | Notes |
|------|---------|-------|
| Sidebar nav labels/order | **MATCH** | `AppLayout.tsx` NAV matches `main.py` ALL_NAV; Restaurant inserted after Inventory |
| Theme tokens | **MATCH** | `#2C3E9A`, `#F16E22`, `#F8FAFC`, zinc dark, radii 8/12/16 |
| Mobile bottom nav | **MATCH** | Home / Sales / Inventory / More |
| Typography / density | **PARTIAL** | MUI tables vs Flet panels; same hierarchy, different chrome |
| Inter / purple redesign | **ABSENT** | Good — Flet palette preserved |

---

## Per-screen verdict

| Screen | Verdict | Visual / IA differences |
|--------|---------|-------------------------|
| Landing | **DIFFERS** | React: Pricing/Features/FAQ only. Flet: Partners, Customer, Contact, product preview tabs (POS/ERP/Ecom), richer hero mockups |
| Login | **MATCH** | Welcome back, MFA reveal, Back to landing |
| Register | **MATCH** | Same field labels / CTA |
| Onboarding | **MATCH** | Step dots Account→Workspace→Done; same fields |
| Dashboard | **PARTIAL** | Same Speedometer/Modern/Classic; React subtitle “Workspace overview” vs Flet “Performance, cash movement…”; denser Flet quick links |
| Manager | **MATCH** | Manager Operations Center + same section titles |
| Inventory | **MATCH** | Add/Edit Product, Stock/Min Stock, transfers |
| Sales | **PARTIAL** | Sales History matches; **missing Restaurant Cashier Desk / Pending Payment Tickets** when restaurant type |
| CRM | **MATCH** | Overview→Partners→Pipeline→Activities→Reports |
| Expenses | **MATCH** | Inline Add Expense + history |
| Invoices | **PARTIAL** | Same title; PDF UX is “Export PDF” path vs Flet Generate/Download; no cancel/delete buttons |
| Claims | **MATCH** | My Claims |
| Accounts | **MATCH** | Full tab order + view presets |
| HR | **PARTIAL** | Same 9 tabs; React table-first vs Flet employee cards |
| Users | **MATCH** | Role-gated tabs; Staff Accounts & Permissions |
| Documents | **PARTIAL** | Same 4 tabs; title “Documents” vs Flet “Documents & Letters” |
| Restaurant | **MATCH** | Restaurant Operations; Catalog→Menu & QR→Tables & Floor→Kitchen→Shift |
| Settings | **PARTIAL** | Admin Portal tabs match; no Settings-embedded Business Reports UI (Flet helper / Manager path) |

---

## Screens that changed visually (summary)

1. **Landing** — simplified marketing shell  
2. **Dashboard** — subtitle + link density  
3. **Sales (restaurant)** — cashier desk absent  
4. **Documents** — shortened title  
5. **HR / Inventory / Expenses** — MUI DataTable chrome vs Flet panel rows (same content, different look)  
6. **Invoices** — action labels / missing cancel-delete affordances  

---

## Score contribution

**UI parity estimate: 78%**  
(Strong shell/theme/module IA; Landing + restaurant Sales + density gaps prevent 90%+.)
