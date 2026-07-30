"""Public restaurant QR menu API and invoice verification."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from html import escape
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from utils.qr_signing import verify_restaurant_table, verify_invoice as verify_invoice_token

router = APIRouter(prefix="/public", tags=["public"])


def _store_path(org_id: int) -> str:
    os.makedirs("uploads", exist_ok=True)
    return os.path.join("uploads", f"restaurant_ops_org_{org_id}.json")


def _load_restaurant(org_id: int) -> dict[str, Any]:
    path = _store_path(org_id)
    if not os.path.isfile(path):
        return {"tables": [], "client_orders": [], "day_menu": []}
    with open(path, encoding="utf-8") as f:
        data = json.load(f) or {}
    data.setdefault("tables", [])
    data.setdefault("client_orders", [])
    data.setdefault("day_menu", [])
    return data


def _save_restaurant(org_id: int, store: dict[str, Any]) -> None:
    with open(_store_path(org_id), "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2)


def _slug(s: str) -> str:
    raw = "".join(ch.lower() if ch.isalnum() else "-" for ch in (s or "").strip())
    while "--" in raw:
        raw = raw.replace("--", "-")
    return raw.strip("-") or "table"


def _find_table(store: dict[str, Any], table_slug: str) -> dict[str, Any] | None:
    slug = (table_slug or "").strip().lower()
    for t in store.get("tables", []):
        order_url = str(t.get("order_url") or "").strip().lower()
        if order_url.endswith(f"/{slug}"):
            return t
        if _slug(str(t.get("name") or "")) == slug:
            return t
    return None


def _next_token(prefix: str, items: list[dict]) -> str:
    day = datetime.now().strftime("%Y%m%d")
    count = sum(1 for it in items if str(it.get("token") or "").startswith(f"{prefix}-{day}-"))
    return f"{prefix}-{day}-{count + 1:03d}"


def _menu_items(store: dict[str, Any]) -> list[dict[str, Any]]:
    day_menu = store.get("day_menu")
    if isinstance(day_menu, list):
        return day_menu
    if isinstance(day_menu, dict):
        ids = day_menu.get("product_ids") or []
        catalog = {int(i.get("id", 0)): i for i in store.get("served_items", []) if i.get("id")}
        return [catalog[i] for i in ids if i in catalog]
    return []


class OrderLineIn(BaseModel):
    item_id: int = Field(ge=0)
    name: str = ""
    quantity: float = Field(gt=0)
    unit_price: float = Field(ge=0)


class PlaceOrderIn(BaseModel):
    items: list[OrderLineIn] = Field(min_length=1, max_length=20)
    customer_name: str = ""
    note: str = ""


@router.get("/restaurant/{org_id}/{table_slug}/menu")
def public_menu(
    org_id: int,
    table_slug: str,
    token: str = Query(""),
    exp: int = Query(0),
):
    if not verify_restaurant_table(org_id, table_slug, token, exp=exp):
        raise HTTPException(status_code=403, detail="Invalid or expired table link")
    store = _load_restaurant(org_id)
    table = _find_table(store, table_slug)
    from utils.app_branding import org_branding_for_ui

    branding = org_branding_for_ui(org_id)
    return {
        "menu": _menu_items(store),
        "branding": branding,
        "table_slug": table_slug,
        "table_id": str(table.get("id") or "") if table else "",
        "table_name": str(table.get("name") or table_slug),
    }


@router.post("/restaurant/{org_id}/{table_slug}/orders")
def place_order(
    org_id: int,
    table_slug: str,
    body: PlaceOrderIn,
    token: str = Query(""),
    exp: int = Query(0),
):
    if not verify_restaurant_table(org_id, table_slug, token, exp=exp):
        raise HTTPException(status_code=403, detail="Invalid or expired table link")
    store = _load_restaurant(org_id)
    table = _find_table(store, table_slug)
    if not table:
        raise HTTPException(status_code=400, detail="Table mapping not found")
    table_id = str(table.get("id") or "")
    menu = _menu_items(store)
    price_by_id = {int(i.get("id", 0)): float(i.get("price", 0) or 0) for i in menu}
    name_by_id = {int(i.get("id", 0)): str(i.get("name") or "Item") for i in menu}

    hour_ago = (datetime.now() - timedelta(hours=1)).isoformat()
    recent = [
        o for o in store.get("client_orders", [])
        if str(o.get("table_id") or "") == table_id
        and str(o.get("source") or "") == "qr-client"
        and str(o.get("created_at") or "") >= hour_ago
    ]
    if len(recent) >= 15:
        raise HTTPException(status_code=429, detail="Too many orders from this table")

    now = datetime.now().isoformat()
    note = body.note.strip()
    cust = body.customer_name.strip()
    created: list[dict[str, Any]] = []
    for line in body.items:
        item_id = int(line.item_id or 0)
        qty = int(line.quantity)
        product_name = name_by_id.get(item_id, line.name or "Item")
        unit_price = price_by_id.get(item_id, line.unit_price)
        title = f'{table.get("name", "Table")}: {qty} x {product_name}'
        if note:
            title = f"{title} — {note}"
        if cust:
            title = f"{cust} • {title}"
        order = {
            "id": f"ord-{int(datetime.now().timestamp() * 1000)}-{item_id}",
            "token": _next_token("ORD", store.get("client_orders", [])),
            "title": title,
            "status": "new",
            "table_id": table_id,
            "product_id": item_id,
            "product_name": product_name,
            "quantity": qty,
            "unit_price": unit_price,
            "note": note,
            "channel": "dine-in",
            "sla_minutes": 15,
            "source": "qr-client",
            "created_at": now,
        }
        store.setdefault("client_orders", []).append(order)
        created.append(order)

    for t in store.get("tables", []):
        if str(t.get("id") or "") == table_id:
            t["status"] = "occupied"
            t["updated_at"] = now
            break
    _save_restaurant(org_id, store)
    return {"message": "Order sent", "orders": created}


@router.get("/restaurant/{org_id}/{table_slug}/orders")
def order_status(
    org_id: int,
    table_slug: str,
    token: str = Query(""),
    exp: int = Query(0),
):
    if not verify_restaurant_table(org_id, table_slug, token, exp=exp):
        raise HTTPException(status_code=403, detail="Invalid or expired table link")
    store = _load_restaurant(org_id)
    table = _find_table(store, table_slug)
    table_id = str(table.get("id") or "") if table else ""
    rows = [
        o for o in store.get("client_orders", [])
        if str(o.get("table_id") or "") == table_id and str(o.get("source") or "") == "qr-client"
    ]
    return {"orders": rows[-20:]}


def _invoice_verify_payload(org_id: int, public_id: str, token: str, exp: int = 0) -> dict:
    from database.db import get_session, InvoiceRow, InvoiceLineRow, OrganizationRow
    from utils.app_branding import org_branding_for_ui, APP_NAME

    pid = (public_id or "").strip()
    if not pid or not verify_invoice_token(org_id, pid, token, exp=exp):
        raise HTTPException(status_code=403, detail="Invalid or forged invoice QR code")

    with get_session() as db:
        inv = (
            db.query(InvoiceRow)
            .filter_by(organization_id=org_id, public_id=pid)
            .first()
        )
        if not inv:
            raise HTTPException(status_code=404, detail="Invoice not found")

        org = db.get(OrganizationRow, org_id)
        lines = db.query(InvoiceLineRow).filter_by(invoice_id=inv.id).all()
        subtotal = round(sum(float(l.quantity or 0) * float(l.unit_price or 0) for l in lines), 2)
        discount = round(subtotal * (float(inv.discount_percent or 0) / 100.0), 2)
        net = round(subtotal - discount, 2)
        vat = round(net * (float(inv.vat_percent or 0) / 100.0), 2)
        total = round(net + vat, 2)

        branding = {}
        try:
            branding = org_branding_for_ui(org_id) or {}
        except Exception:
            branding = {}

        business_name = (
            (branding.get("legal_name") or "").strip()
            or (branding.get("brand_name") or "").strip()
            or (getattr(org, "name", None) or "").strip()
            or APP_NAME
        )

        return {
            "verified": True,
            "system": APP_NAME,
            "message": "This invoice was generated by the system for the business below.",
            "business_name": business_name,
            "branding": {
                "brand_name": business_name,
                "logo_url": branding.get("logo_url") or "",
                "accent_color": branding.get("accent_color") or "",
                "contact": branding.get("contact") or "",
                "tax_id": branding.get("tax_id") or "",
            },
            "invoice": {
                "invoice_number": inv.invoice_number,
                "status": inv.status,
                "customer_name": inv.customer_name,
                "issued_at": inv.created_at.isoformat() if inv.created_at else None,
                "due_date": inv.due_date.isoformat() if inv.due_date else None,
                "currency": getattr(org, "currency", None) or "USD",
                "subtotal": subtotal,
                "discount_percent": float(inv.discount_percent or 0),
                "vat_percent": float(inv.vat_percent or 0),
                "total": total,
                "amount_paid": float(inv.amount_paid or 0),
            },
        }


@router.get("/invoices/{org_id}/{public_id}")
def verify_invoice_public(
    org_id: int,
    public_id: str,
    token: str = Query(""),
    exp: int = Query(0),
):
    """Public invoice authenticity check — no login required; HMAC-gated."""
    return _invoice_verify_payload(org_id, public_id, token, exp=exp)


@router.get("/invoices/{org_id}/{public_id}/view")
def verify_invoice_html(
    org_id: int,
    public_id: str,
    token: str = Query(""),
    exp: int = Query(0),
):
    """Phone-friendly HTML page for QR scans (no SPA required)."""
    try:
        data = _invoice_verify_payload(org_id, public_id, token, exp=exp)
    except HTTPException as exc:
        detail = escape(str(exc.detail))
        html = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Invoice verification failed</title>
<style>body{{font-family:system-ui,sans-serif;background:#f8fafc;margin:0;padding:24px}}
.card{{max-width:480px;margin:0 auto;background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:20px}}
.err{{background:#fef2f2;color:#991b1b;border:1px solid #fecaca;border-radius:8px;padding:12px}}</style></head>
<body><div class="card"><div class="err"><b>Not verified</b><br>{detail}</div>
<p style="color:#64748b;font-size:14px">This QR may be forged, incomplete, or from a different system.</p></div></body></html>"""
        return HTMLResponse(html, status_code=exc.status_code)

    inv = data["invoice"]
    biz = escape(data["business_name"])
    system = escape(data["system"])
    accent = escape((data.get("branding") or {}).get("accent_color") or "#1B4F72")
    issued = (inv.get("issued_at") or "")[:10] or "—"
    due = (inv.get("due_date") or "")[:10] or "—"
    total = f"{inv.get('currency', '')} {float(inv.get('total') or 0):,.2f}".strip()
    html = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Verified — {escape(inv.get('invoice_number') or '')}</title>
<style>
body{{font-family:system-ui,sans-serif;background:#f4f6f8;margin:0;padding:24px;color:#0f172a}}
.card{{max-width:480px;margin:0 auto;background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:20px}}
h1{{margin:0;font-size:20px;color:{accent}}}
.ok{{background:#ecfdf5;color:#065f46;border:1px solid #a7f3d0;border-radius:8px;padding:12px;margin:16px 0}}
.row{{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-bottom:1px solid #f1f5f9;font-size:14px}}
.row span{{color:#64748b}} .row b{{text-align:right}}
.muted{{color:#64748b;font-size:12px;margin-top:16px}}
.chip{{display:inline-block;background:#ecfdf5;color:#065f46;border-radius:999px;padding:4px 10px;font-size:12px;font-weight:600}}
</style></head><body><div class="card">
<h1>{biz}</h1>
<p style="margin:4px 0 0;color:#64748b;font-size:13px">Invoice authenticity check</p>
<div class="ok"><b>✓ Verified authentic</b><br>{escape(data['message'])}</div>
<span class="chip">Issued by {system}</span>
<div style="margin-top:16px">
<div class="row"><span>Invoice #</span><b>{escape(inv.get('invoice_number') or '')}</b></div>
<div class="row"><span>Status</span><b>{escape(inv.get('status') or '')}</b></div>
<div class="row"><span>Customer</span><b>{escape(inv.get('customer_name') or '')}</b></div>
<div class="row"><span>Issued</span><b>{escape(issued)}</b></div>
<div class="row"><span>Due</span><b>{escape(due)}</b></div>
<div class="row"><span>Total</span><b>{escape(total)}</b></div>
</div>
<p class="muted">A valid signature proves this invoice was generated by {system} for {biz}.</p>
</div></body></html>"""
    return HTMLResponse(html)
