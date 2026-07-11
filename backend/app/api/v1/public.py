"""Public restaurant QR menu API."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from utils.qr_signing import verify_restaurant_table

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

    # Flet public menu uses _org_branding (company logo + workspace branding).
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
