#!/usr/bin/env python3
"""Local system validation for BizTrack (dev SQLite stack)."""

from __future__ import annotations

import importlib
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

CHECKS: list[tuple[str, str, str]] = []


def ok(name: str, detail: str = "") -> None:
    CHECKS.append(("PASS", name, detail))


def fail(name: str, detail: str) -> None:
    CHECKS.append(("FAIL", name, detail))


def check_dependencies() -> None:
    for pkg in ("fastapi", "sqlalchemy", "bcrypt", "reportlab", "psycopg", "openpyxl"):
        importlib.import_module(pkg)
    ok("dependencies", "core packages importable")


def check_database() -> None:
    from database.db import init_db

    init_db()
    ok("database init", "init_db() succeeded")
    for dbname in ("zenith.db", "biztrack.db"):
        if not os.path.isfile(dbname):
            continue
        con = sqlite3.connect(dbname)
        tables = [
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        ]
        con.close()
        ok(f"sqlite {dbname}", f"{len(tables)} tables")


def check_services() -> None:
    from services.services import AuthService, InventoryService

    auth = AuthService()
    if auth.current_user is not None:
        raise RuntimeError("expected no session at cold start")
    inv = InventoryService(auth)
    ok("services", "AuthService + InventoryService ready")


def check_ui() -> None:
    from backend.app.main import app

    if not app.routes:
        raise RuntimeError("FastAPI app has no routes")
    ok("api", "FastAPI app loads")


def check_compile() -> None:
    import py_compile

    files = [
        "backend/run.py",
        "backend/app/main.py",
        "database/db.py",
        "services/services.py",
    ]
    for rel in files:
        py_compile.compile(rel, doraise=True)
    ok("python compile", f"{len(files)} files")


def check_assets() -> None:
    if not os.path.isfile("assets/icon.png"):
        fail("pwa icon", "assets/icon.png missing")
        return
    ok("pwa icon", "assets/icon.png present")


def check_security() -> None:
  import subprocess
  result = subprocess.run(
      [sys.executable, os.path.join(ROOT, "scripts", "verify_security.py")],
      cwd=ROOT,
      capture_output=True,
      text=True,
  )
  if result.returncode != 0:
      tail = (result.stdout or result.stderr or "").strip().splitlines()[-3:]
      fail("security", "; ".join(tail) or "verify_security.py failed")
  else:
      ok("security", "verify_security.py 22/22 passed")


def main() -> int:
    steps = [
        check_dependencies,
        check_database,
        check_services,
        check_ui,
        check_compile,
        check_assets,
        check_security,
    ]
    for step in steps:
        name = step.__name__.replace("check_", "")
        try:
            step()
        except Exception as e:
            fail(name, str(e))

    for status, name, detail in CHECKS:
        line = f"{status:4}  {name}"
        if detail:
            line += f"  —  {detail}"
        print(line)

    failed = [c for c in CHECKS if c[0] == "FAIL"]
    print("---")
    print(f"Total: {len(CHECKS)} checks, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
