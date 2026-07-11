#!/usr/bin/env python3
"""HTTP health check for uptime monitoring (cron, Uptime Kuma, etc.)."""

from __future__ import annotations

import os
import sys
import urllib.error
import urllib.request

DEFAULT_URL = os.getenv("BIZTRACK_HEALTH_URL", "http://127.0.0.1:8000/api/health")


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            code = resp.getcode()
            if code != 200:
                print(f"[FAIL] {url} returned HTTP {code}")
                return 1
            body = resp.read(2048).decode("utf-8", errors="replace")
            if '"status"' not in body and '"ok"' not in body:
                print(f"[WARN] {url} HTTP 200 but unexpected body")
    except urllib.error.URLError as e:
        print(f"[FAIL] {url} unreachable: {e}")
        return 1
    print(f"[OK] {url} healthy (HTTP 200)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
