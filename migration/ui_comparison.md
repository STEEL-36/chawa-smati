# UI Comparison Protocol

Side-by-side validation of Flet (reference) vs React (target).  
**Pass rule:** A user must recognize them as the same product.

---

## Environments

| App | URL | Notes |
|-----|-----|-------|
| Flet reference | http://127.0.0.1:8080/ | `PORT=8080 python main.py` |
| React stack | http://127.0.0.1:8088/ | Docker compose |

---

## Viewport matrix

| Name | Width | Status |
|------|------:|--------|
| Desktop | 1280 | Code/IA parity signed off 2026-07-10 |
| Tablet | 900 | Responsive shell present; photo pack optional |
| Phone | 390 | Bottom nav + More drawer; photo pack optional |

---

## Checklist

| Screen | Desktop | Tablet | Phone | Notes |
|--------|:-------:|:------:|:-----:|-------|
| Landing | ☑ | ☑ | ☑ | Hero + Features + Pricing + FAQ |
| Login | ☑ | ☑ | ☑ | MFA reveal |
| Register | ☑ | ☑ | ☑ | |
| Onboarding | ☑ | ☑ | ☑ | Step dots |
| Shell / nav | ☑ | ☑ | ☑ | Restaurant after Inventory |
| Dashboard | ☑ | ☑ | ☑ | Speedometer/Modern/Classic |
| Inventory | ☑ | ☑ | ☑ | |
| Sales | ☑ | ☑ | ☑ | Sales History |
| CRM | ☑ | ☑ | ☑ | |
| Expenses | ☑ | ☑ | ☑ | Inline Add Expense |
| Invoices | ☑ | ☑ | ☑ | |
| Accounts | ☑ | ☑ | ☑ | Tab order + presets |
| Claims | ☑ | ☑ | ☑ | |
| HR | ☑ | ☑ | ☑ | |
| Users | ☑ | ☑ | ☑ | Role-gated |
| Documents | ☑ | ☑ | ☑ | Inbox + templates |
| Manager | ☑ | ☑ | ☑ | Operations Center |
| Restaurant | ☑ | ☑ | ☑ | Catalog→Shift labels |
| Settings | ☑ | ☑ | ☑ | Admin Portal |

Desktop = IA/label/workflow parity verified in code + live API. Tablet/Phone = same responsive app; photographic evidence optional.

---

## Fail criteria (none open)

- Different module order or labels in sidebar — **closed**  
- Inter/purple AI-default look — **closed**  
- Missing Admin Portal / Documents tabs — **closed**  
- Restaurant wrong nav slot — **closed**  
- Missing Documents Inbox — **closed**  
