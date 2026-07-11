#!/usr/bin/env python3
"""Expanded production preflight checks."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_TABLES = [
    "users",
    "organizations",
    "organization_members",
    "products",
    "sales",
    "invoices",
]


def fail(msg: str) -> int:
    print(f"[FAIL] {msg}")
    return 1


def ok(msg: str) -> None:
    print(f"[OK] {msg}")


def warn(msg: str) -> None:
    print(f"[WARN] {msg}")


def _weak_secret(value: str, *, min_len: int = 16) -> bool:
    v = (value or "").strip().lower()
    if len(v) < min_len:
        return True
    weak = {
        "biztrack",
        "change-this-strong-password",
        "password",
        "postgres",
        "changeme",
        "secret",
    }
    return v in weak or v.startswith("biztrack")


def main() -> int:
    env = (os.getenv("BIZTRACK_ENV") or os.getenv("APP_ENV") or "").strip().lower()
    db_url = os.getenv("DATABASE_URL") or os.getenv("BIZTRACK_DATABASE_URL")

    if env != "production":
        return fail("BIZTRACK_ENV (or APP_ENV) must be set to 'production'.")
    ok("Production environment flag is set.")

    if not db_url:
        return fail("DATABASE_URL (or BIZTRACK_DATABASE_URL) is missing.")
    if not db_url.startswith("postgresql"):
        return fail("DATABASE_URL must be PostgreSQL in production.")
    ok("DATABASE_URL points to PostgreSQL.")

    qr = (os.getenv("ZENITH_QR_BASE_URL") or "").strip()
    if not qr:
        warn("ZENITH_QR_BASE_URL is not set — restaurant QR links may be wrong.")
    elif not qr.startswith("https://"):
        warn("ZENITH_QR_BASE_URL should use HTTPS in production.")
    else:
        ok("ZENITH_QR_BASE_URL is set (HTTPS).")

    allow_reg = os.getenv("BIZTRACK_ALLOW_PUBLIC_REGISTER", "true").strip().lower()
    if allow_reg in {"1", "true", "yes", "on"}:
        warn("BIZTRACK_ALLOW_PUBLIC_REGISTER is enabled — consider false for locked-down deploys.")
    else:
        ok("Public self-registration is disabled.")

    jwt_secret = os.getenv("JWT_SECRET", "") or os.getenv("SECRET_KEY", "")
    jwt_low = jwt_secret.strip().lower()
    if (
        len(jwt_secret.strip()) < 32
        or jwt_low in {
            "change-me",
            "change-me-in-production",
            "changeme",
            "secret",
            "password",
            "biztrack",
            "dev-only",
            "placeholder",
            "jwt_secret",
        }
        or jwt_low.startswith(("change-me", "changeme", "dev-only", "placeholder"))
    ):
        return fail(
            "JWT_SECRET is missing or too weak. Use 32+ random characters "
            "(openssl rand -hex 32)."
        )
    ok("JWT_SECRET looks strong enough.")

    pg_pass = os.getenv("POSTGRES_PASSWORD", "")
    s3_secret = os.getenv("S3_SECRET_KEY", "")
    if _weak_secret(pg_pass):
        return fail(
            "POSTGRES_PASSWORD is missing or too weak. Use 16+ random characters (not 'biztrack')."
        )
    ok("POSTGRES_PASSWORD looks strong enough.")
    if s3_secret and _weak_secret(s3_secret):
        warn("S3_SECRET_KEY looks weak — use a long random value in production.")

    uploads = ROOT / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    test_file = uploads / ".write_test"
    try:
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink()
        ok(f"Uploads directory writable: {uploads}")
    except OSError as e:
        return fail(f"Uploads directory not writable ({uploads}): {e}")

    try:
        engine = create_engine(db_url)
        with engine.begin() as conn:
            conn.execute(text("SELECT 1"))
            ok("Database connection is healthy.")

            missing = []
            for table in REQUIRED_TABLES:
                r = conn.execute(
                    text(
                        "SELECT 1 FROM information_schema.tables "
                        "WHERE table_schema='public' AND table_name=:t"
                    ),
                    {"t": table},
                ).fetchone()
                if not r:
                    missing.append(table)
            if missing:
                return fail(f"Missing required tables: {', '.join(missing)}")
            ok("Required tables are present.")
    except Exception as e:
        return fail(f"Database preflight failed: {e}")

    print("[READY] Preflight passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
