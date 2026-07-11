#!/usr/bin/env python3
"""Live API smoke against Docker stack (Phase 7 workflow acceptance).

Usage (host):
  python scripts/smoke_live_api.py
  python scripts/smoke_live_api.py --base http://localhost:8088
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from typing import Any

import httpx

PASS: list[str] = []
FAIL: list[str] = []


def ok(name: str, detail: str = "") -> None:
    PASS.append(f"{name}" + (f" -- {detail}" if detail else ""))
    print(f"PASS  {name}" + (f"  --  {detail}" if detail else ""))


def fail(name: str, detail: str) -> None:
    FAIL.append(f"{name}: {detail}")
    print(f"FAIL  {name}  --  {detail}")


def j(r: httpx.Response) -> Any:
    try:
        return r.json()
    except Exception:
        return {"_raw": r.text[:500]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8088")
    ap.add_argument("--email", default="admin@example.com")
    ap.add_argument("--password", default="AdminPass1!")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    api = f"{base}/api/v1"

    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        # Health / docs
        r = client.get(f"{base}/")
        if r.status_code == 200:
            ok("W0 frontend", f"{base}/ -> 200")
        else:
            fail("W0 frontend", f"status {r.status_code}")

        r = client.get(f"{base}/api/docs")
        if r.status_code == 200:
            ok("W0 openapi", "/api/docs -> 200")
        else:
            fail("W0 openapi", f"status {r.status_code}")

        # Login
        r = client.post(f"{api}/auth/login", json={"email": args.email, "password": args.password})
        if r.status_code != 200:
            fail("W2 login", f"{r.status_code} {r.text[:200]}")
            print("\n--- smoke aborted: cannot login ---")
            return 1
        body = j(r)
        tokens = body.get("tokens") or body
        access = tokens.get("access_token")
        refresh = tokens.get("refresh_token")
        if not access:
            fail("W2 login", "missing access_token")
            return 1
        ok("W2 login", "JWT issued")
        headers = {"Authorization": f"Bearer {access}"}

        # Refresh
        if refresh:
            r = client.post(f"{api}/auth/refresh", json={"refresh_token": refresh})
            if r.status_code == 200 and j(r).get("access_token"):
                access = j(r)["access_token"]
                headers = {"Authorization": f"Bearer {access}"}
                ok("W2 refresh", "access rotated")
            else:
                fail("W2 refresh", f"{r.status_code} {r.text[:200]}")
        else:
            fail("W2 refresh", "no refresh_token in login response")

        # Me / tenancy
        r = client.get(f"{api}/auth/me", headers=headers)
        if r.status_code == 200:
            me = j(r)
            ok("W3 me", f"role={me.get('role')} org={me.get('organization_id')}")
        else:
            fail("W3 me", f"{r.status_code}")
            me = {}

        # MFA status (compatibility)
        r = client.get(f"{api}/auth/mfa/status", headers=headers)
        if r.status_code == 200:
            ok("W2 mfa status", str(j(r)))
        else:
            fail("W2 mfa status", f"{r.status_code}")

        suffix = uuid.uuid4().hex[:6]

        # Inventory
        r = client.post(
            f"{api}/inventory/products",
            headers=headers,
            json={"name": f"Smoke Widget {suffix}", "price": 1500, "cost_price": 900, "stock": 25, "min_stock": 3},
        )
        if r.status_code == 200:
            pid = j(r).get("id")
            ok("W4 inventory create", f"id={pid}")
        else:
            fail("W4 inventory create", f"{r.status_code} {r.text[:200]}")
            pid = None

        # Sales
        if pid:
            r = client.post(f"{api}/sales", headers=headers, json={"product_id": pid, "quantity": 1})
            if r.status_code == 200:
                ok("W4 sale", f"id={j(r).get('id')}")
            else:
                fail("W4 sale", f"{r.status_code} {r.text[:200]}")

        # Expense
        r = client.post(
            f"{api}/expenses",
            headers=headers,
            json={"title": f"Smoke expense {suffix}", "amount": 12000, "category": "Other"},
        )
        if r.status_code == 200:
            ok("W6 expense", f"id={j(r).get('id')}")
        else:
            fail("W6 expense", f"{r.status_code} {r.text[:200]}")

        # Invoice
        if pid:
            r = client.post(
                f"{api}/invoices",
                headers=headers,
                json={"customer_name": f"Smoke Customer {suffix}", "customer_email": f"smoke-{suffix}@example.com"},
            )
            if r.status_code == 200:
                inv_id = j(r).get("id")
                ok("W5 invoice create", f"id={inv_id}")
                r2 = client.post(
                    f"{api}/invoices/{inv_id}/lines",
                    headers=headers,
                    json={
                        "product_id": pid,
                        "product_name": f"Smoke Widget {suffix}",
                        "quantity": 1,
                        "unit_price": 1500,
                        "description": "Smoke line",
                    },
                )
                if r2.status_code == 200:
                    ok("W5 invoice line", "added")
                else:
                    fail("W5 invoice line", f"{r2.status_code} {r2.text[:200]}")
            else:
                fail("W5 invoice create", f"{r.status_code} {r.text[:200]}")

        # Accounts P&L
        r = client.get(f"{api}/accounts/reports/profit-loss", headers=headers)
        if r.status_code == 200:
            ok("W7 accounts P&L", "ok")
        else:
            fail("W7 accounts P&L", f"{r.status_code} {r.text[:200]}")

        # HR
        r = client.post(
            f"{api}/hr/employees",
            headers=headers,
            json={
                "first_name": "Smoke",
                "last_name": f"Worker{suffix}",
                "email": f"smoke.worker.{suffix}@example.com",
                "job_title": "Clerk",
                "salary": 500000,
            },
        )
        if r.status_code == 200:
            ok("W8 hr employee", f"id={j(r).get('id')}")
        else:
            fail("W8 hr employee", f"{r.status_code} {r.text[:200]}")

        # Documents mine + templates
        r = client.get(f"{api}/documents/staff", headers=headers, params={"mine": True})
        if r.status_code == 200:
            ok("W9 documents mine", f"count={len(j(r)) if isinstance(j(r), list) else 'ok'}")
        else:
            fail("W9 documents mine", f"{r.status_code}")

        r = client.get(f"{api}/documents/inbox", headers=headers)
        if r.status_code == 200:
            ok("W9 documents inbox", "ok")
        else:
            fail("W9 documents inbox", f"{r.status_code}")

        # Claims
        r = client.post(
            f"{api}/claims",
            headers=headers,
            json={
                "title": f"Smoke claim {suffix}",
                "amount": 5000,
                "category": "Transport",
                "date": time.strftime("%Y-%m-%d"),
                "receipt_note": "taxi",
            },
        )
        if r.status_code == 200:
            ok("W6 claim submit", f"id={j(r).get('id')}")
        else:
            fail("W6 claim submit", f"{r.status_code} {r.text[:200]}")

        # CRM
        r = client.get(f"{api}/crm", headers=headers)
        if r.status_code == 200:
            ok("W4 crm store", "ok")
        else:
            fail("W4 crm store", f"{r.status_code}")

        # Manager
        r = client.get(f"{api}/manager/approvals", headers=headers)
        if r.status_code == 200:
            ok("W11 manager approvals", "ok")
        else:
            r = client.get(f"{api}/manager/ops", headers=headers)
            if r.status_code == 200:
                ok("W11 manager ops", "ok")
            else:
                fail("W11 manager", f"approvals={r.status_code}")

        # Restaurant (may 403 if not restaurant workspace — still check route)
        r = client.get(f"{api}/restaurant", headers=headers)
        if r.status_code in (200, 403, 404):
            ok("W10 restaurant route", f"status={r.status_code}")
        else:
            fail("W10 restaurant route", f"{r.status_code}")

        # Settings profile
        r = client.get(f"{api}/settings/profile", headers=headers)
        if r.status_code == 200:
            ok("W12 settings profile", str(j(r).get("business_name") or "ok"))
        else:
            fail("W12 settings profile", f"{r.status_code}")

        # Users list (admin)
        r = client.get(f"{api}/users", headers=headers)
        if r.status_code == 200:
            ok("W3 users list", "ok")
        else:
            fail("W3 users list", f"{r.status_code}")

        # Dashboard
        r = client.get(f"{api}/dashboard/summary", headers=headers)
        if r.status_code == 200:
            ok("W1 dashboard", "ok")
        else:
            r = client.get(f"{api}/dashboard", headers=headers)
            if r.status_code == 200:
                ok("W1 dashboard", "ok (/dashboard)")
            else:
                fail("W1 dashboard", f"{r.status_code}")

    print()
    print(f"Total: {len(PASS) + len(FAIL)} checks, {len(FAIL)} failed, {len(PASS)} passed")
    if FAIL:
        print("Failures:")
        for f in FAIL:
            print(f"  - {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
