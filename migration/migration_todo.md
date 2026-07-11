# Migration TODO — Remaining Work

**Last updated:** 2026-07-09  
**Core migration:** ✅ Complete  
**Items below are post-migration enhancements, not blockers**

---

## High Priority (production hardening)

- [ ] Wire email/SMS for password reset links (API token flow exists)
- [ ] Expand backend test coverage toward 80% (currently security + API smoke)
- [ ] Add Playwright E2E for critical React flows (login, sales, inventory)

## Medium Priority (feature parity depth)

- [ ] Migrate CRM JSON store → PostgreSQL tables
- [ ] Migrate Restaurant JSON store → PostgreSQL tables
- [ ] Odoo-style form wizards for Accounts (journal entry composer)
- [ ] Advanced analytics charts on Dashboard (recharts integration)
- [ ] HR payroll run UI depth (payslip preview)

## Low Priority (enterprise scale)

- [ ] Horizontal API scaling (multiple replicas + sticky sessions or stateless JWT-only)
- [ ] Alembic autogenerate from fresh PostgreSQL (replace no-op `001_baseline`)
- [ ] Frontend i18n (multi-language)
- [ ] SSO / OAuth2 providers (Google, Microsoft)

## Documented — Cannot Auto-Migrate

| Item | Reason | Workaround |
|------|--------|------------|
| Flet desktop builds | Platform-specific Flet CLI | Use React PWA |
| Flet WebSocket session | Replaced by JWT | `hydrate_auth()` per request |
| Email delivery | No SMTP configured | Dev returns reset token in API response |

---

## Module Verification Checklist

| Module | API | React | Verified |
|--------|-----|-------|----------|
| Dashboard | ✅ | ✅ | ✅ smoke test |
| Inventory | ✅ | ✅ | ✅ smoke test |
| Sales | ✅ | ✅ | ✅ smoke test |
| Expenses | ✅ | ✅ | ✅ smoke test |
| Invoices | ✅ | ✅ | ✅ smoke test |
| Accounts | ✅ | ✅ | ✅ E2E |
| HR | ✅ | ✅ | ✅ smoke test |
| Users | ✅ | ✅ | ✅ smoke test |
| Documents | ✅ | ✅ | ✅ smoke test |
| Claims | ✅ | ✅ | ✅ smoke test |
| Settings | ✅ | ✅ | ✅ smoke test |
| CRM | ✅ | ✅ | ✅ smoke test |
| Restaurant | ✅ | ✅ | ✅ E2E |
| Reports | ✅ | ✅ | ✅ E2E |
| Manager | ✅ | ✅ | Manual |
| Public QR | ✅ | ✅ | Manual |
