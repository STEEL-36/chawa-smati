# Known Issues — RC1

**Product:** Chawa Smati (BizTrack)  
**Date:** 2026-07-10  
**Severity key:** P0 blocker · P1 should-fix before wide rollout · P2 polish · Info

---

## Open issues

| ID | Severity | Area | Description | Workaround / plan |
|----|----------|------|-------------|-------------------|
| KI-01 | P2 | Landing | Product suite preview uses a placeholder panel when hero PNGs are not bundled in React static assets | Optional: copy `assets/landing/*` into frontend public assets |
| KI-02 | P2 | CRM export | “Excel” export is TSV with `application/vnd.ms-excel` (not binary XLSX) | Acceptable for ops; native XLSX deferred |
| KI-03 | P2 | UI density | MUI spacing may differ slightly from Flet desktop pixel layout | Functional/label/nav parity accepted for RC1 |
| KI-04 | P1 | Email | Password-reset / notification SMTP delivery not verified in this RC environment | Configure SMTP before relying on forgot-password in production |
| KI-05 | P1 | TLS | Local RC stack serves HTTP on `:8088`; production must terminate TLS (nginx/ALB) | Follow `DEPLOYMENT_GUIDE.md` SSL section |
| KI-06 | Info | Host tooling | Host machine may lack local `npm`; frontend build is validated via Docker image | Use Docker for CI/release builds |
| KI-07 | Info | MinIO | Compose defines MinIO; some local RC runs may omit starting MinIO if not required for smoke | Start full stack including MinIO for upload-heavy UAT |
| KI-08 | P2 | Coverage | Backend API line coverage ~69% (meets gate); manager/public/documents still thinner | Expand tests post-RC if risk appetite requires |

---

## Resolved during RC1

| ID | Description |
|----|-------------|
| RC1-01 | Production JWT gate false-positive: substring `secret` rejected valid secrets → tightened to exact/prefix placeholders only |
| RC1-02 | Backend restart loop after over-strict JWT check → fixed; smoke 22/22 restored |

---

## Explicitly out of scope (not defects)

- New features / modules  
- UI redesign, rebrand, color/layout changes  
- Architecture refactors  
- Pixel-perfect photographic tablet/phone QA vs Flet  

---

## Reporting

File new RC defects with: repro steps, role, org/business type, request/response (redact secrets), and whether Docker or local.
