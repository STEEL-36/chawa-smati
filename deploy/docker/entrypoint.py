#!/usr/bin/env python3
"""Container entrypoint: wait for PostgreSQL, init schema, optional SQLite import, run app."""

from __future__ import annotations

import os
import sys
import time

from sqlalchemy import create_engine, text


def _wait_for_database(url: str, attempts: int = 45) -> None:
    for i in range(attempts):
        try:
            with create_engine(url).connect() as conn:
                conn.execute(text("SELECT 1"))
            print("[entrypoint] Database is ready.")
            return
        except Exception as exc:
            print(f"[entrypoint] Waiting for database ({i + 1}/{attempts}): {exc}")
            time.sleep(2)
    raise SystemExit("[entrypoint] Database did not become ready in time.")


def _maybe_import_sqlite() -> None:
    sqlite_url = (os.getenv("SQLITE_URL") or "").strip()
    if not sqlite_url:
        return
    from utils.migrate_sqlite_to_postgres import migrate

    print(f"[entrypoint] Importing SQLite data from {sqlite_url} ...")
    try:
        migrate(
            sqlite_url=sqlite_url,
            postgres_url=os.environ["DATABASE_URL"],
            wipe_target=False,
        )
        print("[entrypoint] SQLite import complete.")
    except RuntimeError as exc:
        if "already has data" in str(exc):
            print("[entrypoint] PostgreSQL already has data; skipping SQLite import.")
            return
        raise


def _assert_production_secrets() -> None:
    env = (os.getenv("BIZTRACK_ENV") or os.getenv("APP_ENV") or "").strip().lower()
    if env not in {"prod", "production"}:
        return
    jwt = (os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY") or "").strip()
    weak_exact = {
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
    low = jwt.lower()
    if len(jwt) < 32 or low in weak_exact or low.startswith(("change-me", "changeme", "dev-only", "placeholder")):
        raise SystemExit(
            "[entrypoint] Refusing to start: JWT_SECRET is missing or too weak for production."
        )


def main() -> None:
    db_url = os.environ.get("DATABASE_URL") or os.environ.get("BIZTRACK_DATABASE_URL")
    if not db_url:
        raise SystemExit("[entrypoint] DATABASE_URL is required.")

    _assert_production_secrets()
    _wait_for_database(db_url)

    if db_url.startswith("postgresql"):
        import subprocess

        subprocess.run([sys.executable, "scripts/run_migrations.py"], check=True)
    else:
        from database.db import init_db

        init_db()
    print("[entrypoint] Schema initialized.")

    _maybe_import_sqlite()

    print("[entrypoint] Starting Chawa Smati API ...")
    os.execvp(sys.executable, [sys.executable, "-m", "backend.run"])


if __name__ == "__main__":
    main()
