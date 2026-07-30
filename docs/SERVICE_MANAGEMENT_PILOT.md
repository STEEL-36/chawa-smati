# Service Management — Pilot Runbook (Phase 1A)

## Deploy (flags off — default)

1. Backup Postgres (`pg_dump` or `scripts/vps_safe_update.sh`).
2. Deploy the new image/tag and restart (`docker compose up -d`).
3. Smoke as an **inventory tenant** with no service flags:
   - Login → Sales, Inventory, Invoices, Accounts, Reports
   - Create/update a product **without** choosing a type (must remain `storable`)
   - POS sale and invoice confirm behave as before

All `services.*` flags default to **false**. Existing tenants see no new Inventory type selector and no Services nav.

## Enable catalog on one pilot org

**UI (admin):** Admin Portal → **Service Features** → enable **Service catalog** → Save.

**API:**

```http
PUT /api/v1/settings/services
Authorization: Bearer <admin token>
Content-Type: application/json

{
  "catalog": true,
  "job_cards": false,
  "appointments": false,
  "contracts": false,
  "field_service": false,
  "recurring": false,
  "warranty": false
}
```

## Pilot checklist (`services.catalog` only)

- [ ] Inventory form shows Storable / Service; service hides stock/min stock
- [ ] Create service product; sell via POS — stock unchanged; revenue booked
- [ ] Mixed invoice (parts + labour) — only parts reduce stock
- [ ] Transfer pickers omit services; API rejects service transfer lines
- [ ] Low-stock list ignores service products
- [ ] Flag-off sibling org still unchanged

## Immediate rollback (no redeploy)

Set all `services.*` flags back to `false` for the org (Admin Portal or `PUT /settings/services`).

## Job cards (Phase 1B)

Enable `job_cards` only after 1A pilot is stable. Services nav appears for admin/manager when the flag is on. Flag off → `/api/v1/services/job-cards` returns **404**.
