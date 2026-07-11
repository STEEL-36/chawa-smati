#!/usr/bin/env python3
"""Seed a fresh database with admin workspace (idempotent)."""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)


def main() -> int:
    from database.db import OrganizationMemberRow, OrganizationRow, UserRow, engine, get_session, init_db
    from services.services import AuthService, _pw_hash

    if engine.dialect.name == "sqlite":
        init_db()

    admin_email = (os.getenv("SEED_ADMIN_EMAIL") or "admin@example.com").strip().lower()
    admin_password = os.getenv("SEED_ADMIN_PASSWORD") or "AdminPass1!"
    org_name = os.getenv("SEED_ORG_NAME") or "Chawa Smati Demo"
    org_slug = (os.getenv("SEED_ORG_SLUG") or "chawa-demo").strip().lower()

    with get_session() as db:
        existing = db.query(UserRow).filter_by(email=admin_email).first()
        if existing:
            print(f"[seed] Admin already exists: {admin_email}")
            return 0

    auth = AuthService()
    user = auth.register("System Admin", admin_email, admin_password, admin_password)
    auth.create_workspace(
        org_name,
        "Retail / General",
        "TZS",
        18.0,
        timezone="Africa/Dar_es_Salaam",
        default_invoice_due_days=30,
    )
    with get_session() as db:
        org = db.query(OrganizationRow).filter_by(name=org_name).first()
        if org and org_slug and org.slug != org_slug:
            org.slug = org_slug
            db.commit()

    print("[seed] Created workspace and admin user:")
    print(f"  Email:    {admin_email}")
    print(f"  Password: {admin_password}")
    print(f"  Org:      {org_name}")
    print("[seed] Set BIZTRACK_ALLOW_PUBLIC_REGISTER=false in production.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
