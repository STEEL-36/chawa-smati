"""Capture React /app/dashboard at a phone viewport into landing/hero_phone.png."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

import websocket

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
AUTH = FRONTEND / "public" / "landing" / "_auth.json"
OUT = FRONTEND / "public" / "landing" / "hero_phone.png"
BASE = os.getenv("CAPTURE_BASE", "http://127.0.0.1:5173")
PORT = int(os.getenv("CDP_PORT", "9333"))

CHROME = next(
    (
        p
        for p in [
            os.getenv("CHROME_PATH"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ]
        if p and Path(p).is_file()
    ),
    None,
)


def _http_json(url: str, method: str = "GET"):
    req = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode())


def main() -> None:
    if not CHROME:
        raise SystemExit("Chrome not found")
    if not AUTH.is_file():
        raise SystemExit(f"Missing {AUTH}")
    auth = json.loads(AUTH.read_text(encoding="utf-8"))

    user_data = Path(os.environ.get("TEMP", ".")) / "tiba-mobile-cdp"
    user_data.mkdir(parents=True, exist_ok=True)

    proc = subprocess.Popen(
        [
            CHROME,
            f"--remote-debugging-port={PORT}",
            "--remote-allow-origins=*",
            f"--user-data-dir={user_data}",
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--no-first-run",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(40):
            try:
                _http_json(f"http://127.0.0.1:{PORT}/json/version")
                break
            except Exception:
                time.sleep(0.25)
        else:
            raise SystemExit("CDP did not start")

        try:
            tab = _http_json(f"http://127.0.0.1:{PORT}/json/new?{urllib.parse.quote(BASE + '/', safe='')}", method="PUT")
        except Exception:
            tabs = _http_json(f"http://127.0.0.1:{PORT}/json/list")
            tab = next((t for t in tabs if t.get("type") == "page"), tabs[0])
        ws_url = tab["webSocketDebuggerUrl"]
        ws = websocket.create_connection(ws_url, timeout=60)
        msg_id = 0

        def send(method: str, params: dict | None = None, wait: bool = True):
            nonlocal msg_id
            msg_id += 1
            payload = {"id": msg_id, "method": method}
            if params:
                payload["params"] = params
            ws.send(json.dumps(payload))
            if not wait:
                return None
            while True:
                raw = ws.recv()
                data = json.loads(raw)
                if data.get("id") == msg_id:
                    if "error" in data:
                        raise RuntimeError(data["error"])
                    return data.get("result")

        send("Page.enable")
        send("Runtime.enable")
        send(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": 390,
                "height": 844,
                "deviceScaleFactor": 2,
                "mobile": True,
            },
        )
        send(
            "Emulation.setUserAgentOverride",
            {
                "userAgent": (
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 "
                    "Mobile/15E148 Safari/604.1"
                )
            },
        )

        send("Page.navigate", {"url": f"{BASE}/"})
        time.sleep(2)
        send(
            "Runtime.evaluate",
            {
                "expression": (
                    f"localStorage.setItem('access_token', {json.dumps(auth['access_token'])});"
                    + (
                        f"localStorage.setItem('refresh_token', {json.dumps(auth['refresh_token'])});"
                        if auth.get("refresh_token")
                        else ""
                    )
                    + "true"
                ),
                "returnByValue": True,
            },
        )
        send("Page.navigate", {"url": f"{BASE}/app/dashboard"})
        # Wait for dashboard text
        for _ in range(60):
            result = send(
                "Runtime.evaluate",
                {
                    "expression": (
                        "(() => { const t = document.body && document.body.innerText || '';"
                        " return t.includes('Dashboard') || t.includes('Revenue') || t.includes('Net margin'); })()"
                    ),
                    "returnByValue": True,
                },
            )
            if result and result.get("result", {}).get("value"):
                break
            time.sleep(0.5)
        time.sleep(2.0)

        shot = send(
            "Page.captureScreenshot",
            {"format": "png", "fromSurface": True, "captureBeyondViewport": False},
        )
        png = base64.b64decode(shot["data"])
        OUT.write_bytes(png)
        # Mirror to assets + D: copies
        for dest in [
            ROOT / "assets" / "landing" / "hero_phone.png",
            Path(r"D:\deskreen-master\deskreen-master\zenith_v5\frontend\public\landing\hero_phone.png"),
            Path(r"D:\deskreen-master\deskreen-master\zenith_v5\assets\landing\hero_phone.png"),
        ]:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(png)
        print(f"wrote {OUT} ({len(png)} bytes)")
        ws.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
