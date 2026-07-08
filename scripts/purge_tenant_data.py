#!/usr/bin/env python3
"""Remove all tenants, users, and related business data for a clean slate."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import func, text

from database.db import OrganizationMemberRow, OrganizationRow, UserRow, engine, get_session, init_db
from database.migrations import ensure_audit_log_immutability

# Child tables first (FK-safe order for SQLite with foreign_keys=ON).
_PURGE_TABLES = [
    "journal_lines",
    "journal_entries",
    "invoice_lines",
    "inventory_transfer_lines",
    "payslips",
    "applicants",
    "appraisals",
    "attendance",
    "leave_requests",
    "expense_claims",
    "bank_transactions",
    "report_records",
    "discount_requests",
    "sales",
    "expenses",
    "invoices",
    "bills",
    "products",
    "inventory_transfers",
    "accounts",
    "bank_accounts",
    "budgets",
    "assets",
    "documents",
    "contracts",
    "employees",
    "departments",
    "leave_types",
    "payroll_runs",
    "job_postings",
    "company_logos",
    "staff_documents",
    "letter_templates",
    "claim_routing",
    "expense_limits",
    "report_runs",
    "upload_sessions",
    "background_jobs",
    "audit_logs",
    "organization_members",
    "business_profiles",
    "users",
    "organizations",
]


def _table_exists(conn, name: str) -> bool:
    if engine.dialect.name == "sqlite":
        row = conn.execute(
            text("SELECT 1 FROM sqlite_master WHERE type='table' AND name=:n"),
            {"n": name},
        ).fetchone()
        return row is not None
    return bool(
        conn.execute(
            text(
                "SELECT 1 FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_name = :n"
            ),
            {"n": name},
        ).fetchone()
    )


def purge_tenant_data() -> dict[str, int]:
    init_db()
    removed: dict[str, int] = {}

    with get_session() as db:
        before = {
            "users": db.query(func.count(UserRow.id)).scalar() or 0,
            "organizations": db.query(func.count(OrganizationRow.id)).scalar() or 0,
            "members": db.query(func.count(OrganizationMemberRow.id)).scalar() or 0,
        }

    with engine.begin() as conn:
        if engine.dialect.name == "sqlite":
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            conn.execute(text("DROP TRIGGER IF EXISTS audit_logs_no_update"))
            conn.execute(text("DROP TRIGGER IF EXISTS audit_logs_no_delete"))
        elif engine.dialect.name == "postgresql":
            conn.execute(text('DROP TRIGGER IF EXISTS audit_logs_no_mutate ON "audit_logs"'))
        for table in _PURGE_TABLES:
            if not _table_exists(conn, table):
                continue
            result = conn.execute(text(f"DELETE FROM {table}"))
            count = result.rowcount if result.rowcount is not None and result.rowcount >= 0 else 0
            if count:
                removed[table] = count
        if engine.dialect.name == "sqlite":
            conn.execute(text("PRAGMA foreign_keys=ON"))

    ensure_audit_log_immutability()

    with get_session() as db:
        after = {
            "users": db.query(func.count(UserRow.id)).scalar() or 0,
            "organizations": db.query(func.count(OrganizationRow.id)).scalar() or 0,
            "members": db.query(func.count(OrganizationMemberRow.id)).scalar() or 0,
        }

    return {**{f"before_{k}": v for k, v in before.items()}, **removed, **{f"after_{k}": v for k, v in after.items()}}


def main() -> int:
    stats = purge_tenant_data()
    print("Tenant data purge complete")
    print(f"  Users:         {stats.get('before_users', 0)} -> {stats.get('after_users', 0)}")
    print(f"  Organizations: {stats.get('before_organizations', 0)} -> {stats.get('after_organizations', 0)}")
    print(f"  Memberships:   {stats.get('before_members', 0)} -> {stats.get('after_members', 0)}")
    detail = {k: v for k, v in stats.items() if k not in stats or not k.startswith(("before_", "after_"))}
    if detail:
        print("  Rows removed by table:")
        for table, count in sorted(detail.items()):
            print(f"    {table}: {count}")
    ok = stats.get("after_users", 1) == 0 and stats.get("after_organizations", 1) == 0
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
