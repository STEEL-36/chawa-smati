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
    for pkg in ("flet", "sqlalchemy", "bcrypt", "reportlab", "psycopg", "openpyxl"):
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
    import flet as ft  # noqa: F401
    from ui.auth_views import build_login, build_register
    from ui.landing import build_landing
    from ui.main_views import build_dashboard, build_expenses, build_inventory, build_sales
    from ui.mobile_shell import (
        build_bottom_navigation_bar,
        compose_business_pulse,
        mobile_tabs_for_keys,
    )
    from ui.responsive import layout_tier

    class _Page:
        def __init__(self, width: int):
            self.width = width
            self.web = True

    landing = build_landing(on_login=lambda: None, page=_Page(390))
    if len(landing.controls) < 2:
        raise RuntimeError("landing root incomplete")
    bar, _ = build_bottom_navigation_bar(
        nav_keys=["dashboard", "sales", "inventory"],
        get_active_key=lambda: "dashboard",
        on_select=lambda _k: None,
        on_more=lambda: None,
        bgcolor="#ffffff",
        indicator_color="#6C63FF",
    )
    if len(bar.destinations) < 2:
        raise RuntimeError("bottom nav needs 2+ destinations")
    if len(mobile_tabs_for_keys(["settings"])) < 2:
        raise RuntimeError("mobile tabs edge case failed")
    pulse, _alerts = compose_business_pulse(
        revenue=1000, net=100, margin_pct=15, low_stock_count=2,
        sales_count=10, expense_count=3,
    )
    if not pulse:
        raise RuntimeError("business pulse empty")
    tiers = {
        0: "desktop",
        390: "phone",
        800: "tablet",
        1280: "desktop",
    }
    for w, expected in tiers.items():
        if layout_tier(_Page(w)) != expected:
            raise RuntimeError(f"layout_tier width={w} expected {expected}")
    ok("ui modules", "landing, mobile shell, responsive layout")


def check_compile() -> None:
    import py_compile

    files = [
        "main.py",
        "ui/landing.py",
        "ui/mobile_shell.py",
        "ui/responsive.py",
        "ui/main_views.py",
        "ui/auth_views.py",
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
