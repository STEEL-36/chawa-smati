"""Post-remediation live verification."""
import json
import urllib.request
import urllib.error

BASE_API = "http://127.0.0.1:8000"
BASE_FE = "http://127.0.0.1:5173"
results = {}


def req_api(method, path, data=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(BASE_API + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            raw = resp.read().decode()
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = raw[:200]
            return resp.status, payload
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw[:200]
        return e.code, payload


def req_fe(path):
    r = urllib.request.Request(BASE_FE + path)
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            html = resp.read().decode(errors="ignore")
            return resp.status, "id=\"root\"" in html or "<!DOCTYPE html" in html[:200].lower()
    except urllib.error.HTTPError as e:
        return e.code, False


# P0-1 refresh
st, login = req_api("POST", "/api/v1/platform/auth/login", {
    "email": "platform_owner@chawasmart.local",
    "password": "PlatformOwner1!",
})
refresh = login.get("refresh_token") if isinstance(login, dict) else None
st_ref, ref_body = req_api("POST", "/api/v1/platform/auth/refresh", {"refresh_token": refresh})
results["refresh"] = {"status": st_ref, "has_access_token": bool(ref_body.get("access_token") if isinstance(ref_body, dict) else False)}

# P0-2 suspend login
import uuid
suffix = uuid.uuid4().hex[:8]
email = f"remed-{suffix}@example.com"
req_api("POST", "/api/v1/auth/register", {
    "full_name": "Remed", "email": email, "password": "AdminPass1!", "confirm": "AdminPass1!",
})
st_l, tlogin = req_api("POST", "/api/v1/auth/login", {"email": email, "password": "AdminPass1!"})
tok = tlogin.get("tokens", {}).get("access_token") if isinstance(tlogin, dict) else None
if tok and not tlogin.get("organization_id"):
    req_api("POST", "/api/v1/auth/workspace", {
        "business_name": f"Remed {suffix}", "business_type": "Other", "currency": "USD",
        "vat_percent": 16, "timezone": "UTC", "default_invoice_due_days": 30,
    }, tok)
    st_l, tlogin = req_api("POST", "/api/v1/auth/login", {"email": email, "password": "AdminPass1!"})
org_id = tlogin.get("organization_id") if isinstance(tlogin, dict) else None
old_token = tlogin.get("tokens", {}).get("access_token") if isinstance(tlogin, dict) else None

st_p, plogin = req_api("POST", "/api/v1/platform/auth/login", {
    "email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!",
})
ptok = plogin.get("access_token") if isinstance(plogin, dict) else None
if org_id and ptok:
    req_api("PATCH", f"/api/v1/platform/tenants/{org_id}/status", {"status": "suspended"}, ptok)
    st_sus_login, sus_body = req_api("POST", "/api/v1/auth/login", {"email": email, "password": "AdminPass1!"})
    st_me, _ = req_api("GET", "/api/v1/auth/me", None, old_token)
    results["suspend"] = {
        "login_after_suspend_status": st_sus_login,
        "login_detail": sus_body.get("detail") if isinstance(sus_body, dict) else sus_body,
        "existing_token_me_status": st_me,
    }
    req_api("PATCH", f"/api/v1/platform/tenants/{org_id}/status", {"status": "active"}, ptok)

# P1 support route
st_sup, sup = req_api("GET", "/api/v1/platform/support", None, ptok)
results["support"] = {"status": st_sup, "has_failed_logins": "failed_logins" in (sup if isinstance(sup, dict) else {})}

# P1 frontend pages
pages = [
    "/platform/login", "/platform/dashboard", "/platform/tenants", "/platform/users",
    "/platform/plans", "/platform/billing", "/platform/audit",
]
fe = {}
for p in pages:
    code, spa = req_fe(p)
    fe[p] = {"status": code, "spa_shell": spa}
results["frontend"] = fe

print(json.dumps(results, indent=2))
