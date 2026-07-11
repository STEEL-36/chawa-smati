import json
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8765"


def req(method, path, data=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(data).encode() if data else None
    r = urllib.request.Request(BASE + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            raw = resp.read().decode()
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = raw[:300]
            return resp.status, payload
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw[:300]
        return e.code, payload


st, login = req(
    "POST",
    "/api/v1/platform/auth/login",
    {"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
)
refresh = login.get("refresh_token")
access = login.get("access_token")
print("refresh_valid", req("POST", "/api/v1/platform/auth/refresh", {"refresh_token": refresh}))
print("support_exact", req("GET", "/api/v1/platform/support", None, access))
print("support_overview", req("GET", "/api/v1/platform/support/overview", None, access))

email = "verify-admin-c71b8dba@example.com"
req("PATCH", "/api/v1/platform/tenants/808/status", {"status": "suspended"}, access)
print("login_after_suspend", req("POST", "/api/v1/auth/login", {"email": email, "password": "ResetPass2!", "mfa_code": ""}))
st_me, me = req("GET", "/api/v1/auth/me", None, access)  # wrong token type
# get tenant token while suspended
st_l, tlogin = req("POST", "/api/v1/auth/login", {"email": email, "password": "ResetPass2!", "mfa_code": ""})
if st_l == 200:
    tok = tlogin.get("tokens", {}).get("access_token")
    print("me_after_suspend_login", req("GET", "/api/v1/auth/me", None, tok))
req("PATCH", "/api/v1/platform/tenants/808/status", {"status": "active"}, access)
