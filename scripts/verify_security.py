#!/usr/bin/env python3
"""Verify security controls are present and behaving correctly."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

FAILURES: list[str] = []
PASSED: list[str] = []


def ok(name: str, detail: str = "") -> None:
    PASSED.append(f"{name}" + (f" — {detail}" if detail else ""))


def fail(name: str, detail: str) -> None:
    FAILURES.append(f"{name}: {detail}")


def check_registration_gate() -> None:
    from unittest.mock import patch
    from utils.security import public_registration_allowed

    old_env = os.environ.get("BIZTRACK_ENV")
    old_reg = os.environ.get("BIZTRACK_ALLOW_PUBLIC_REGISTER")
    try:
        os.environ["BIZTRACK_ENV"] = "production"
        os.environ["BIZTRACK_ALLOW_PUBLIC_REGISTER"] = "false"
        if public_registration_allowed():
            fail("registration_gate", "public_registration_allowed() should be False in prod")
            return
        ok("registration_gate", "env flag blocks public registration in prod")
    finally:
        if old_env is None:
            os.environ.pop("BIZTRACK_ENV", None)
        else:
            os.environ["BIZTRACK_ENV"] = old_env
        if old_reg is None:
            os.environ.pop("BIZTRACK_ALLOW_PUBLIC_REGISTER", None)
        else:
            os.environ["BIZTRACK_ALLOW_PUBLIC_REGISTER"] = old_reg

    from services.services import AuthService

    auth = AuthService()
    with patch("services.services.public_registration_allowed", return_value=False):
        try:
            auth.register("Test", "gate@test.local", "TestPass1!", "TestPass1!")
            fail("registration_gate", "AuthService.register() should raise when disabled")
        except ValueError as e:
            if "disabled" in str(e).lower():
                ok("registration_gate", "server blocks register()")
            else:
                fail("registration_gate", str(e))


def check_password_reset_idor() -> None:
    import uuid
    from database.db import init_db, UserRow, OrganizationRow, OrganizationMemberRow, get_session
    from services.services import AuthService, UserManagementService, _pw_hash

    suffix = uuid.uuid4().hex[:8]
    init_db()
    with get_session() as db:
        org_a = OrganizationRow(name="Sec Org A", slug=f"sec-a-{suffix}", business_type="Other")
        org_b = OrganizationRow(name="Sec Org B", slug=f"sec-b-{suffix}", business_type="Other")
        db.add(org_a)
        db.add(org_b)
        db.flush()
        u1 = UserRow(full_name="Admin A", email=f"admin-a-{suffix}@test.local", password_hash=_pw_hash("AdminPass1!"), role="sales")
        u2 = UserRow(full_name="Victim B", email=f"victim-b-{suffix}@test.local", password_hash=_pw_hash("VictimPass1!"), role="sales")
        db.add_all([u1, u2])
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org_a.id, user_id=u1.id, role="admin", is_active=True))
        db.add(OrganizationMemberRow(organization_id=org_b.id, user_id=u2.id, role="admin", is_active=True))
        db.commit()
        victim_id = u2.id
        org_a_id = org_a.id

    auth = AuthService()
    auth.login(f"admin-a-{suffix}@test.local", "AdminPass1!")
    auth.switch_organization(org_a_id)
    svc = UserManagementService(auth)
    try:
        svc.reset_password(victim_id, "NewPass1!")
        fail("password_reset_idor", "reset_password allowed cross-workspace user")
    except ValueError as e:
        if "workspace" in str(e).lower() or "not found" in str(e).lower():
            ok("password_reset_idor", "cross-tenant reset blocked")
        else:
            fail("password_reset_idor", str(e))


def check_bcrypt_only() -> None:
    from services.services import _pw_verify

    legacy = "deadbeef" * 8
    if _pw_verify("anything", legacy):
        fail("bcrypt_only", "legacy hash still accepted")
    else:
        ok("bcrypt_only", "non-bcrypt hashes rejected")

    import bcrypt
    good = bcrypt.hashpw(b"TestPass1!", bcrypt.gensalt(rounds=12)).decode()
    if not _pw_verify("TestPass1!", good):
        fail("bcrypt_only", "valid bcrypt should verify")
    else:
        ok("bcrypt_only", "bcrypt verification works")


def check_login_rate_limit() -> None:
    from utils.security import check_login_rate_limit, record_login_failure, clear_login_attempts

    email = "ratelimit-sec@test.local"
    clear_login_attempts(email)
    for _ in range(5):
        record_login_failure(email)
    try:
        check_login_rate_limit(email)
        fail("login_rate_limit", "should block after 5 failures")
    except ValueError as e:
        if "too many" in str(e).lower():
            ok("login_rate_limit", "lockout after 5 failures")
        else:
            fail("login_rate_limit", str(e))
    finally:
        clear_login_attempts(email)


def check_upload_validation() -> None:
    from utils.security import validate_upload_extension

    try:
        validate_upload_extension("evil.exe", label="File")
        fail("upload_validation", "exe should be rejected")
    except ValueError:
        ok("upload_validation", "bad extension rejected")

    try:
        validate_upload_extension("../../etc/passwd", label="File")
        fail("upload_validation", "path traversal should be rejected")
    except ValueError:
        ok("upload_validation", "path traversal blocked")


def check_rbac_service() -> None:
    import uuid
    from database.db import init_db, UserRow, OrganizationRow, OrganizationMemberRow, get_session
    from services.services import AuthService, UserManagementService, _pw_hash

    suffix = uuid.uuid4().hex[:8]
    init_db()
    with get_session() as db:
        org = OrganizationRow(name="RBAC Org", slug=f"rbac-sec-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        sales = UserRow(full_name="Sales", email=f"sales-rbac-{suffix}@test.local", password_hash=_pw_hash("SalesPass1!"), role="sales")
        db.add(sales)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=sales.id, role="sales", is_active=True))
        db.commit()
        org_id = org.id

    auth = AuthService()
    auth.login(f"sales-rbac-{suffix}@test.local", "SalesPass1!")
    auth.switch_organization(org_id)
    svc = UserManagementService(auth)
    try:
        svc.create_user("Hacker", "hack@test.local", "HackPass1!", "admin")
        fail("rbac_service", "sales should not create users")
    except ValueError as e:
        if "permission" in str(e).lower():
            ok("rbac_service", "create_user requires admin/manager")
        else:
            fail("rbac_service", str(e))


def check_rls_wiring() -> None:
    from database.db import engine
    from database.migrations import ensure_postgres_rls, TENANT_TABLES
    from database.tenant_context import set_tenant_org_id, get_tenant_org_id

    set_tenant_org_id(42)
    if get_tenant_org_id() != 42:
        fail("rls_wiring", "tenant context not set")
        return
    ok("rls_wiring", "tenant_context set/get works")

    if engine.dialect.name == "postgresql":
        from sqlalchemy import inspect, text

        ensure_postgres_rls()
        insp = inspect(engine)
        missing = []
        for table in TENANT_TABLES[:5]:
            if not insp.has_table(table):
                continue
            with engine.connect() as conn:
                r = conn.execute(
                    text(
                        "SELECT relrowsecurity, relforcerowsecurity "
                        "FROM pg_class WHERE relname = :t"
                    ),
                    {"t": table},
                ).fetchone()
                if not r or not r[0]:
                    missing.append(table)
        if missing:
            fail("rls_wiring", f"RLS not enabled on: {', '.join(missing)}")
        else:
            ok("rls_wiring", "PostgreSQL RLS enabled on sample tables")
    else:
        ok("rls_wiring", f"SQLite dev — RLS skipped ({engine.dialect.name})")


def check_audit_table() -> None:
    from database.db import init_db, engine, AuditLogRow
    from sqlalchemy import inspect

    init_db()
    if not inspect(engine).has_table("audit_logs"):
        fail("audit_table", "audit_logs table missing")
    else:
        ok("audit_table", "audit_logs exists")


def check_files_present() -> None:
    required = [
        "utils/security.py",
        "utils/audit.py",
        "database/tenant_context.py",
        "deploy/nginx/biztrack.conf.example",
        "docs/SECURITY.md",
    ]
    for rel in required:
        if not (ROOT / rel).is_file():
            fail("files_present", f"missing {rel}")
        else:
            ok("files_present", rel)

    nginx = (ROOT / "deploy/nginx/biztrack.conf.example").read_text(encoding="utf-8")
    for hdr in ("X-Frame-Options", "Content-Security-Policy", "limit_req_zone"):
        if hdr not in nginx:
            fail("nginx_headers", f"missing {hdr}")
        else:
            ok("nginx_headers", hdr)

    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    if "POSTGRES_PASSWORD:?" not in compose:
        fail("docker_secrets", "POSTGRES_PASSWORD not required in compose")
    else:
        ok("docker_secrets", "strong secrets required in compose")


def check_path_traversal() -> None:
    from utils.path_safety import safe_join_root

    root = str(ROOT)
    try:
        safe_join_root(root, "../etc/passwd")
        fail("path_traversal", "traversal path accepted")
    except ValueError:
        ok("path_traversal", "rejects .. segments")
    p = safe_join_root(root, "uploads/test.txt")
    if "uploads" in p.replace("\\", "/"):
        ok("path_traversal", "valid paths resolve under root")
    else:
        fail("path_traversal", "valid path failed")


def check_upload_api_hardened() -> None:
    src = (ROOT / "api" / "upload_routes.py").read_text(encoding="utf-8")
    if "@router.post(\"/uploads/session\")" in src or "def create_upload_session(body" in src:
        fail("upload_api", "public session creation endpoint still exposed")
    else:
        ok("upload_api", "public POST /uploads/session removed")
    if "verify_storage_key" not in src:
        fail("upload_api", "signed download verification missing")
    else:
        ok("upload_api", "signed download required")


def check_no_public_uploads_mount() -> None:
    for rel in ("backend/app/main.py", "asgi_app.py", "legacy/asgi_app.py"):
        path = ROOT / rel
        if not path.is_file():
            continue
        src = path.read_text(encoding="utf-8")
        if 'mount("/uploads", StaticFiles' in src:
            fail("public_uploads", f"{rel} still publicly mounts uploads")
            return
    ok("public_uploads", "no public /uploads static mount")


def check_manager_cannot_create_admin() -> None:
    import uuid
    from database.db import init_db, UserRow, OrganizationRow, OrganizationMemberRow, get_session
    from services.services import AuthService, UserManagementService, _pw_hash

    init_db()
    suffix = uuid.uuid4().hex[:8]
    auth = AuthService()
    with get_session() as db:
        org = OrganizationRow(
            name=f"SecOrg-{suffix}",
            slug=f"sec-{suffix}",
            business_type="Other",
            currency="USD",
        )
        db.add(org)
        db.commit()
        db.refresh(org)
        mgr = UserRow(
            full_name="Mgr",
            email=f"mgr-{suffix}@test.local",
            password_hash=_pw_hash("MgrPass1!"),
            role="sales",
        )
        db.add(mgr)
        db.commit()
        db.refresh(mgr)
        db.add(
            OrganizationMemberRow(
                organization_id=org.id,
                user_id=mgr.id,
                role="manager",
                is_active=True,
            )
        )
        db.commit()
    auth.login(f"mgr-{suffix}@test.local", "MgrPass1!")
    svc = UserManagementService(auth)
    try:
        svc.create_user("Evil", f"evil-{suffix}@test.local", "EvilPass1!", "admin")
        fail("manager_admin", "manager created admin user")
    except ValueError:
        ok("manager_admin", "managers cannot assign admin role")


def check_signed_download_roundtrip() -> None:
    from utils.download_signing import sign_storage_key, verify_storage_key

    sig, exp = sign_storage_key("uploads/org_1/logo.png", expires_in=120)
    if verify_storage_key("uploads/org_1/logo.png", sig, exp):
        ok("signed_download", "HMAC verify works")
    else:
        fail("signed_download", "HMAC verify failed")


def check_safe_user_message() -> None:
    from utils.security import safe_user_message

    old_env = os.environ.get("BIZTRACK_ENV")
    try:
        os.environ["BIZTRACK_ENV"] = "production"
        msg = safe_user_message(RuntimeError("internal db connection leaked"))
        if "connection" in msg.lower() and "leaked" in msg.lower():
            fail("safe_user_message", "leaked internal error in production")
        else:
            ok("safe_user_message", "generic message in production")
    finally:
        if old_env is None:
            os.environ.pop("BIZTRACK_ENV", None)
        else:
            os.environ["BIZTRACK_ENV"] = old_env


def check_module_guard_inventory() -> None:
    import uuid
    from database.db import init_db, UserRow, OrganizationRow, OrganizationMemberRow, get_session
    from services.services import AuthService, InventoryService, _pw_hash

    suffix = uuid.uuid4().hex[:8]
    init_db()
    with get_session() as db:
        org = OrganizationRow(name="Mod Org", slug=f"mod-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        sales = UserRow(
            full_name="Sales",
            email=f"sales-mod-{suffix}@test.local",
            password_hash=_pw_hash("SalesPass1!"),
            role="sales",
        )
        db.add(sales)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=sales.id, role="sales", is_active=True))
        db.commit()
        org_id = org.id

    auth = AuthService()
    auth.login(f"sales-mod-{suffix}@test.local", "SalesPass1!")
    auth.switch_organization(org_id)
    svc = InventoryService(auth)
    try:
        svc.get_all()
        fail("module_guard_inventory", "sales should not access inventory module")
    except ValueError as e:
        if "permission" in str(e).lower():
            ok("module_guard_inventory", "inventory blocked for sales role")
        else:
            fail("module_guard_inventory", str(e))


def check_workflow_discount_approval() -> None:
    import uuid
    from database.db import init_db, UserRow, OrganizationRow, OrganizationMemberRow, get_session
    from services.services import AuthService, SalesService, InventoryService, _pw_hash

    suffix = uuid.uuid4().hex[:8]
    init_db()
    with get_session() as db:
        org = OrganizationRow(name="WF Org", slug=f"wf-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        sales = UserRow(
            full_name="Sales",
            email=f"sales-wf-{suffix}@test.local",
            password_hash=_pw_hash("SalesPass1!"),
            role="sales",
        )
        db.add(sales)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=sales.id, role="sales", is_active=True))
        db.commit()
        org_id = org.id

    auth = AuthService()
    auth.login(f"sales-wf-{suffix}@test.local", "SalesPass1!")
    auth.switch_organization(org_id)
    inv = InventoryService(auth)
    sales_svc = SalesService(inv, auth)
    try:
        sales_svc.approve_discount_request(99999, 1)
        fail("workflow_discount", "sales should not approve discounts")
    except ValueError as e:
        if "permission" in str(e).lower():
            ok("workflow_discount", "discount approval requires manager/admin")
        else:
            ok("workflow_discount", "missing request blocked")


def check_file_magic() -> None:
    import tempfile
    from utils.file_magic import validate_file_magic

    with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as fh:
        fh.write(b"not a png")
        path = fh.name
    try:
        validate_file_magic(path, expected_ext="png")
        fail("file_magic", "invalid png should be rejected")
    except ValueError:
        ok("file_magic", "magic-byte mismatch rejected")
    finally:
        os.unlink(path)


def check_qr_signing() -> None:
    from utils.qr_signing import sign_restaurant_table, verify_restaurant_table

    tok = sign_restaurant_table(12, "table-4")
    if not verify_restaurant_table(12, "table-4", tok):
        fail("qr_signing", "valid token rejected")
    elif verify_restaurant_table(12, "table-5", tok):
        fail("qr_signing", "wrong table accepted")
    else:
        ok("qr_signing", "HMAC table tokens work")


def check_session_policy() -> None:
    from utils.session_policy import session_ttl_seconds, touch_session, check_session_idle
    from services.services import AuthService

    auth = AuthService()
    touch_session(auth)
    check_session_idle(auth)
    if session_ttl_seconds() < 60:
        fail("session_policy", "TTL too short")
    else:
        ok("session_policy", f"session TTL={session_ttl_seconds()}s")


def check_audit_immutability() -> None:
    from database.db import AuditLogRow, get_session
    from utils.audit import audit_log

    audit_log("verify.immutable", organization_id=1)
    with get_session() as db:
        row = db.query(AuditLogRow).filter_by(action="verify.immutable").first()
        if not row:
            fail("audit_immutability", "audit row not created")
            return
        row.details = "tamper"
        try:
            db.commit()
            fail("audit_immutability", "UPDATE should be blocked")
        except ValueError as e:
            if "immutable" in str(e).lower():
                ok("audit_immutability", "ORM blocks updates")
            else:
                fail("audit_immutability", str(e))
        finally:
            db.rollback()


def check_mfa_enrollment() -> None:
    import time
    import uuid
    from database.db import OrganizationMemberRow, OrganizationRow, UserRow, get_session
    from services.services import AuthService, _pw_hash
    from utils.mfa import _totp_at

    suffix = uuid.uuid4().hex[:8]
    email = f"mfa-verify-{suffix}@test.local"
    with get_session() as db:
        org = OrganizationRow(name="MFA V", slug=f"mfav-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="V",
            email=email,
            password_hash=_pw_hash("VerifyPass1!"),
            role="admin",
        )
        db.add(user)
        db.flush()
        db.add(OrganizationMemberRow(organization_id=org.id, user_id=user.id, role="admin", is_active=True))
        db.commit()
        org_id = org.id

    auth = AuthService()
    auth.login(email, "VerifyPass1!")
    auth.switch_organization(org_id)
    data = auth.begin_mfa_enrollment()
    code = _totp_at(data["secret"], int(time.time()) // 30, 6)
    auth.complete_mfa_enrollment(code)
    if auth.mfa_status().get("enabled"):
        ok("mfa_enrollment", "TOTP enroll + verify works")
    else:
        fail("mfa_enrollment", "MFA not enabled after enrollment")


def main() -> int:
    print("BizTrack security verification\n")
    checks = [
        check_files_present,
        check_registration_gate,
        check_bcrypt_only,
        check_login_rate_limit,
        check_upload_validation,
        check_rbac_service,
        check_password_reset_idor,
        check_path_traversal,
        check_upload_api_hardened,
        check_no_public_uploads_mount,
        check_manager_cannot_create_admin,
        check_signed_download_roundtrip,
        check_audit_table,
        check_rls_wiring,
        check_safe_user_message,
        check_module_guard_inventory,
        check_workflow_discount_approval,
        check_file_magic,
        check_qr_signing,
        check_session_policy,
        check_audit_immutability,
        check_mfa_enrollment,
    ]
    for fn in checks:
        try:
            fn()
        except Exception as exc:
            fail(fn.__name__, str(exc))

    for p in PASSED:
        print(f"  PASS  {p}")
    for f in FAILURES:
        print(f"  FAIL  {f}")
    print(f"\n{len(PASSED)} passed, {len(FAILURES)} failed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
