#!/usr/bin/env python3
"""Apply database schema — Alembic upgrade or init_db fallback."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)


def _run_postgres_extras() -> None:
    from database.migrations import (
        enforce_postgres_email_constraints,
        ensure_audit_log_immutability,
        ensure_mfa_columns,
        ensure_performance_indexes,
        ensure_postgres_rls,
        migrate_erp_foundation,
    )

    enforce_postgres_email_constraints()
    ensure_performance_indexes()
    ensure_mfa_columns()
    ensure_audit_log_immutability()
    ensure_postgres_rls()
    migrate_erp_foundation()


def main() -> int:
    db_url = os.getenv("DATABASE_URL") or os.getenv("BIZTRACK_DATABASE_URL")
    if not db_url:
        print("[migrate] No DATABASE_URL — using SQLite via init_db()")
        from database.db import init_db
        from database.migrations import (
            fix_sqlite_legacy_single_column_uniques,
            migrate_legacy_multitenant,
            normalize_claim_routing_roles,
            normalize_staff_document_recipient_roles,
            migrate_erp_foundation,
        )

        init_db()
        migrate_legacy_multitenant()
        migrate_erp_foundation()
        fix_sqlite_legacy_single_column_uniques()
        normalize_staff_document_recipient_roles()
        normalize_claim_routing_roles()
        print("[migrate] Schema ready (SQLite).")
        return 0

    ini = os.path.join(ROOT, "backend", "alembic.ini")
    env = {**os.environ, "DATABASE_URL": db_url}
    backend_dir = os.path.join(ROOT, "backend")
    print("[migrate] Running alembic upgrade head...")
    alembic_bin = shutil.which("alembic")
    cmd = (
        [alembic_bin, "-c", ini, "upgrade", "head"]
        if alembic_bin
        else [sys.executable, "-m", "alembic.config", "-c", ini, "upgrade", "head"]
    )
    result = subprocess.run(
        cmd,
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        print("[migrate] Alembic failed.")
        return 1

    print(result.stdout or "[migrate] Alembic upgrade complete.")
    if db_url.startswith("postgresql"):
        print("[migrate] Applying PostgreSQL extras (indexes, RLS)...")
        _run_postgres_extras()
    print("[migrate] Database schema is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
