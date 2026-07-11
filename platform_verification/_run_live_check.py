"""Live platform verification runner — executed once for reality check."""
import json
import base64
import sqlite3
import uuid
import urllib.request
import urllib.error
from pathlib import Path

BASE = "http://127.0.0.1:8765"
results = {}

candidates = [Path("zenith.db"), Path("biztrack.db")]
db_path = next((p for p in candidates if p.exists()), None)
results["db_file"] = str(db_path) if db_path else None


def req(method, path, data=None, token=None):
    url = BASE + path
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read().decode()
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = raw
            return resp.status, payload
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        return e.code, payload


def decode_jwt(token):
    part = token.split(".")[1]
    part += "=" * (-len(part) % 4)
    return json.loads(base64.urlsafe_b64decode(part))


tables = [
    "platform_users", "platform_sessions", "platform_audit_logs", "plans",
    "subscriptions", "tenant_status", "tenant_usage", "tenant_billing_profiles", "payments",
]
db_info = {}
if db_path:
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    existing = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    for t in tables:
        if t in existing:
            cnt = cur.execute(f"SELECT COUNT(*) FROM [{t}]").fetchone()[0]
            fks = cur.execute(f"PRAGMA foreign_key_list('{t}')").fetchall()
            db_info[t] = {
                "exists": True,
                "rows": cnt,
                "fks": [{"table": fk[2], "from": fk[3], "to": fk[4]} for fk in fks],
            }
        else:
            db_info[t] = {"exists": False, "rows": 0, "fks": []}
    con.close()
results["database"] = db_info

owner = {}
if db_path:
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    existing_tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if "platform_users" in existing_tables:
        row = cur.execute(
            "SELECT id,email,platform_role,is_active,password_hash,mfa_enabled FROM platform_users WHERE lower(email)=?",
            ("platform_owner@chawasmart.local",),
        ).fetchone()
        if row:
            owner = {
                "exists": True,
                "id": row[0],
                "email": row[1],
                "platform_role": row[2],
                "is_active": bool(row[3]),
                "password_hash_present": bool(row[4]),
                "password_hash_prefix": (row[4] or "")[:7],
                "mfa_enabled": bool(row[5]),
            }
        else:
            owner = {"exists": False, "reason": "table exists but owner row missing"}
    else:
        owner = {"exists": False, "reason": "platform_users table missing"}
    con.close()
results["platform_owner"] = owner

st, login = req(
    "POST",
    "/api/v1/platform/auth/login",
    {"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
)
results["platform_login"] = {"status": st, "body_keys": list(login.keys()) if isinstance(login, dict) else str(login)}
plat_token = login.get("access_token") if isinstance(login, dict) else None
plat_refresh = login.get("refresh_token") if isinstance(login, dict) else None
results["platform_jwt"] = decode_jwt(plat_token) if plat_token else None

suffix = uuid.uuid4().hex[:8]
email = f"verify-admin-{suffix}@example.com"
req(
    "POST",
    "/api/v1/auth/register",
    {"full_name": "Verify Admin", "email": email, "password": "AdminPass1!", "confirm": "AdminPass1!"},
)
st2, tlogin = req("POST", "/api/v1/auth/login", {"email": email, "password": "AdminPass1!", "mfa_code": ""})
tenant_token = None
tenant_jwt = None
org_id = None
if st2 == 200 and isinstance(tlogin, dict):
    tenant_token = tlogin.get("tokens", {}).get("access_token")
    org_id = tlogin.get("organization_id")
    if tenant_token and not org_id:
        req(
            "POST",
            "/api/v1/auth/workspace",
            {
                "business_name": f"Verify Org {suffix}",
                "business_type": "Other",
                "currency": "USD",
                "vat_percent": 16,
                "timezone": "UTC",
                "default_invoice_due_days": 30,
            },
            tenant_token,
        )
        st2b, tlogin2 = req("POST", "/api/v1/auth/login", {"email": email, "password": "AdminPass1!", "mfa_code": ""})
        if st2b == 200 and isinstance(tlogin2, dict):
            tenant_token = tlogin2.get("tokens", {}).get("access_token")
            org_id = tlogin2.get("organization_id")
    if tenant_token:
        tenant_jwt = decode_jwt(tenant_token)
results["tenant_jwt"] = tenant_jwt
results["tenant_email"] = email
results["tenant_org_id"] = org_id

endpoints = [
    ("POST", "/api/v1/platform/auth/refresh", {"refresh_token": plat_refresh or ""}, None),
    (
        "POST",
        "/api/v1/platform/auth/reset-password",
        {"token": "invalid", "password": "PlatformOwner1!", "confirm": "PlatformOwner1!"},
        None,
    ),
    ("GET", "/api/v1/platform/dashboard", None, plat_token),
    ("GET", "/api/v1/platform/tenants", None, plat_token),
    ("GET", "/api/v1/platform/users", None, plat_token),
    ("GET", "/api/v1/platform/plans", None, plat_token),
    ("GET", "/api/v1/platform/billing", None, plat_token),
    ("GET", "/api/v1/platform/support/overview", None, plat_token),
    ("GET", "/api/v1/platform/audit", None, plat_token),
    ("POST", "/api/v1/platform/auth/logout", None, plat_token),
]
api_results = []
for method, path, data, token in endpoints:
    st, payload = req(method, path, data, token)
    api_results.append({
        "method": method,
        "path": path,
        "status": st,
        "has_data": bool(payload),
        "detail": payload.get("detail") if isinstance(payload, dict) and "detail" in payload else None,
        "keys": list(payload.keys()) if isinstance(payload, dict) else None,
        "count": len(payload) if isinstance(payload, list) else None,
    })
results["apis"] = api_results

st, login2 = req(
    "POST",
    "/api/v1/platform/auth/login",
    {"email": "platform_owner@chawasmart.local", "password": "PlatformOwner1!"},
)
plat_token = login2.get("access_token") if st == 200 else plat_token

st, tenants = req("GET", "/api/v1/platform/tenants", None, plat_token)
target_org = org_id
if isinstance(tenants, dict) and tenants.get("items"):
    for it in tenants["items"]:
        if it.get("id") == org_id:
            target_org = org_id
            break
    else:
        target_org = tenants["items"][0]["id"]

suspend = {}
if target_org:
    st_s, body_s = req("PATCH", f"/api/v1/platform/tenants/{target_org}/status", {"status": "suspended"}, plat_token)
    st_t, tlogin_s = req("POST", "/api/v1/auth/login", {"email": email, "password": "AdminPass1!", "mfa_code": ""})
    st_a, body_a = req("PATCH", f"/api/v1/platform/tenants/{target_org}/status", {"status": "active"}, plat_token)
    st_t2, tlogin_a = req("POST", "/api/v1/auth/login", {"email": email, "password": "AdminPass1!", "mfa_code": ""})
    suspend = {
        "tenant_id": target_org,
        "suspend_status": st_s,
        "suspend_body_status": body_s.get("status") if isinstance(body_s, dict) else None,
        "login_after_suspend_status": st_t,
        "login_after_suspend_detail": tlogin_s.get("detail") if isinstance(tlogin_s, dict) else None,
        "activate_status": st_a,
        "login_after_activate_status": st_t2,
    }
results["tenant_mgmt"] = suspend

st_u, users = req("GET", "/api/v1/platform/users", None, plat_token)
uid = None
if isinstance(users, dict):
    for it in users.get("items", []):
        if it.get("email") == email:
            uid = it["id"]
            break
pwd_reset = {}
if uid:
    st_r, _ = req("POST", f"/api/v1/platform/users/{uid}/reset-password", {"new_password": "ResetPass2!"}, plat_token)
    st_old, _ = req("POST", "/api/v1/auth/login", {"email": email, "password": "AdminPass1!", "mfa_code": ""})
    st_new, _ = req("POST", "/api/v1/auth/login", {"email": email, "password": "ResetPass2!", "mfa_code": ""})
    pwd_reset = {
        "user_id": uid,
        "reset_status": st_r,
        "old_login_status": st_old,
        "new_login_status": st_new,
    }
results["password_reset"] = pwd_reset

imp = {}
if target_org:
    st_i, imp_body = req("POST", f"/api/v1/platform/tenants/{target_org}/impersonate", None, plat_token)
    imp_token = imp_body.get("access_token") if isinstance(imp_body, dict) else None
    blocks = []
    if imp_token:
        for method, path, payload in [
            ("POST", "/api/v1/inventory/products", {"name": "ImpTest", "price": 1, "stock": 1, "category": "Other"}),
            ("PATCH", "/api/v1/inventory/products/1", {"name": "ImpEdit"}),
            ("DELETE", "/api/v1/inventory/products/99999", None),
            ("POST", "/api/v1/expenses", {"title": "ImpExp", "amount": 1, "category": "Other"}),
            ("POST", "/api/v1/invoices", {"customer_name": "X", "customer_email": "x@example.com"}),
        ]:
            st_b, det = req(method, path, payload, imp_token)
            blocks.append({"method": method, "path": path, "status": st_b})
    req("POST", "/api/v1/platform/impersonation/end", None, plat_token)
    imp = {"impersonate_status": st_i, "mutation_attempts": blocks}
results["impersonation"] = imp

st_a, audit = req("GET", "/api/v1/platform/audit?limit=100", None, plat_token)
actions = []
if isinstance(audit, list):
    actions = sorted({a.get("action") for a in audit if a.get("action")})
results["audit_actions"] = actions

expected = [
    "platform.login", "tenant.suspended", "tenant.active",
    "user.password_reset", "impersonation.start", "impersonation.end",
]
results["audit_expected_present"] = {a: (a in actions) for a in expected}

# cross-token rejection
st_cross, _ = req("GET", "/api/v1/auth/me", None, plat_token)
st_cross2, _ = req("GET", "/api/v1/platform/dashboard", None, tenant_token)
results["token_isolation"] = {
    "platform_token_on_tenant_me": st_cross,
    "tenant_token_on_platform_dashboard": st_cross2,
    "tokens_different": plat_token != tenant_token if plat_token and tenant_token else None,
}

print(json.dumps(results, indent=2, default=str))
