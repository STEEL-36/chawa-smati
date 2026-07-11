# Data Integrity Report — Phase A Verification

**Date:** 2026-07-10  
**Mode:** Audit only (no code changes)  
**Evidence sources:** `services/services.py`, `backend/app/deps.py`, `tests/test_phase_a_integrity.py` (6/6 PASS)

---

## Workflow 1 — Inventory

| Step | Expected | Observed | Result |
|------|----------|----------|--------|
| Create product | Product row for org | `POST /inventory/products` → `add_product` | **PASS** |
| Add / set stock | Absolute target on-hand | `PATCH .../stock?stock=N` → `set_stock` | **PASS** |
| Set stock correction | Stock=50 when already 50 stays 50 | Phase A test assertion | **PASS** |
| Decrease / increase | Absolute 20 then 35 | Phase A test | **PASS** |
| Sell stock | Stock decreases by qty | Sale 2 → stock 10→8 | **PASS** |

**Workflow 1: PASS**

Notes:
- `update_stock(pid, delta)` still exists for internal delta ops (sale uses in-session decrement).
- Public PATCH is absolute (`set_stock`).

---

## Workflow 6 — Transaction rollback

| Step | Expected | Observed | Result |
|------|----------|----------|--------|
| Stock + SaleRow same commit | One DB session | `create_sale` lines 1688–1708 | **PASS** (design) |
| Force inventory failure mid-sale | No SaleRow; stock unchanged | **No automated test injects failure between steps** | **FAIL** (verification gap) |
| Exception before `commit()` | Rollback implied by SQLAlchemy session discard | Plausible but unproven | **PARTIAL** |
| Journal failure rolls back sale | Sale undone if GL fails | GL runs **after** commit; `ValueError` swallowed | **FAIL** vs full ACID claim |

**Workflow 6: PARTIAL**

Honest verdict: stock+sale atomicity is implemented for the happy path and pre-commit exceptions; there is **no** end-to-end forced-failure rollback test, and GL is **not** in the same transaction as stock+sale.

---

## Cross-cutting integrity

| Check | Result |
|-------|--------|
| CoA seeded for GL (`seed_org_defaults_session`) | **PASS** (workspace create + Phase A tests) |
| Phase A integrity tests | **6/6 PASS** |

---

## Pass/fail summary (this file)

| Workflow | Verdict |
|----------|---------|
| 1 Inventory | **PASS** |
| 6 Rollback | **PARTIAL** |
