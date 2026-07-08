# Security Risk Register

| ID | Risk | Severity | Status | Mitigation |
|----|------|----------|--------|------------|
| R1 | Public upload session spoofing | Critical | **Closed** | Internal-only session creation |
| R2 | Public `/uploads` static mount | Critical | **Closed** | HMAC signed downloads |
| R3 | Path traversal on downloads | Critical | **Closed** | `safe_join_root()` |
| R4 | Service-layer RBAC gaps | High | **Closed** | `@guarded_service` on all modules |
| R5 | Unsigned restaurant QR links | High | **Closed** | HMAC tokens (`utils/qr_signing.py`) |
| R6 | Narrow audit coverage | Medium | **Mitigated** | Expanded finance/HR/inventory audit events |
| R7 | No magic-byte validation | Medium | **Closed** | `utils/file_magic.py` in upload pipeline |
| R8 | Optional ClamAV | Medium | **Mitigated** | `VIRUS_SCAN_STRICT` + prod default strict |
| R9 | No MFA | Medium | **Open** | TOTP scaffold; set `MFA_REQUIRED=true` when ready |
| R10 | In-memory rate limits | Medium | **Open** | Require `REDIS_URL` multi-instance prod |
| R11 | SQLite dev without RLS | Low | **Accepted** | PostgreSQL mandatory in production |
| R12 | CSP `unsafe-inline` (Flet) | Low | **Open** | Tighten when Flet web allows |

Review quarterly or after major releases.
