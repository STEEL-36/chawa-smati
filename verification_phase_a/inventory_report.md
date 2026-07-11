# Inventory Report — Phase A Verification

**Date:** 2026-07-10  
**Mode:** Audit only

---

## Workflow 1 — Inventory ops

| Step | Result | Evidence |
|------|--------|----------|
| Create product | **PASS** | `InventoryService.add_product` / `POST /inventory/products` |
| Set stock absolute | **PASS** | `set_stock` + PATCH `stock` query |
| Sell decreases stock | **PASS** | `create_sale` in-session decrement; API test 10→8 |
| Absolute vs delta mismatch | **PASS** (fixed in Phase A) | PATCH no longer calls `update_stock(delta=N)` |

**Workflow 1: PASS**

---

## Workflow 3 — Restaurant inventory link

| Step | Expected | Observed | Result |
|------|----------|----------|--------|
| Menu item + `inventory_product_id` | Link stored on served item | `update_served_item(..., inventory_product_id=)` | **PASS** |
| Place / settle order | Sale uses linked SKU not menu id | `_resolve_inventory_product_id` | **PASS** |
| Missing link | Fail loudly | `Settlement blocked: …` | **PASS** |
| Inventory deduction | Linked product stock −qty | Test 20→18 | **PASS** |
| Sales journal | `SALE-{id}` via injected accounts | Wiring PASS; settlement test does not assert JE | **PASS*** |

\*PASS with caveat: journal path is the same as `create_sale` + deps injection; not re-asserted in settlement test.

| Step | Result |
|------|--------|
| Close table posts sales before invoice | **PASS** (`close_table` sale loop then confirm/paid) |

**Workflow 3: PASS**

---

## Pass/fail summary (this file)

| Workflow | Verdict |
|----------|---------|
| 1 Inventory | **PASS** |
| 3 Restaurant | **PASS** |
