# Chawa Smati — Permissions Matrix

Server enforcement: `@guarded_service(module)` on all tenant services + `require_workspace_roles()` on elevated workflows.

| Module | admin | manager | accountant | sales | inventory | hr | restaurant_* |
|--------|:-----:|:-------:|:----------:|:-----:|:---------:|:--:|:------------:|
| dashboard | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| manager | ✓ | ✓ | — | — | — | — | — |
| inventory | ✓ | ✓ | — | — | ✓ | — | — |
| sales | ✓ | ✓ | — | ✓ | — | — | cashier |
| crm | ✓ | ✓ | — | ✓ | — | — | — |
| expenses | ✓ | ✓ | ✓ | — | — | — | — |
| invoices | ✓ | ✓ | ✓ | ✓ | — | — | — |
| accounts | ✓ | ✓ | ✓ | — | — | — | — |
| hr | ✓ | ✓ | — | — | — | ✓ | — |
| settings | ✓ | — | — | — | — | — | — |
| documents | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| claims | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| users | ✓ | ✓ | — | — | — | — | — |
| restaurant | ✓ | ✓ | — | ✓ | ✓ | — | ✓ |

## Workflow-only actions (role gate beyond module)

| Action | Allowed roles |
|--------|----------------|
| Create admin user | admin only |
| Approve discount request | admin, manager |
| Approve/reject leave | admin, manager, hr |
| Approve/reject expense claim | admin, manager, accountant, hr |
| Approve inter-workspace inventory transfer | manager, admin (destination workspace) |
| Cancel inventory transfer | admin (source workspace) |

Source of truth: `models/models.py` → `ROLE_ACCESS` and service methods in `services/services.py`.
