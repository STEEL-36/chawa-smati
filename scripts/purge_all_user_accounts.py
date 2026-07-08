#!/usr/bin/env python3
"""Remove all user login accounts (users + workspace memberships)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import func, text

from database.db import OrganizationMemberRow, UserRow, engine, get_session, init_db


def purge_all_user_accounts() -> tuple[int, int]:
    init_db()
    with get_session() as db:
        before_users = db.query(func.count(UserRow.id)).scalar() or 0
        before_members = db.query(func.count(OrganizationMemberRow.id)).scalar() or 0

    with engine.begin() as conn:
        if engine.dialect.name == "sqlite":
            conn.execute(text("PRAGMA foreign_keys=OFF"))
        conn.execute(text("DELETE FROM organization_members"))
        conn.execute(text("DELETE FROM users"))
        if engine.dialect.name == "sqlite":
            conn.execute(text("PRAGMA foreign_keys=ON"))

    with get_session() as db:
        after_users = db.query(func.count(UserRow.id)).scalar() or 0
        after_members = db.query(func.count(OrganizationMemberRow.id)).scalar() or 0

    return before_users, after_users if after_users == 0 else before_users - after_users


def main() -> int:
    before, _ = purge_all_user_accounts()
    with get_session() as db:
        remaining = db.query(func.count(UserRow.id)).scalar() or 0
    print(f"Removed {before} user account(s). Remaining: {remaining}.")
    return 0 if remaining == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
