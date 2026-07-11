"""Restaurant POS operations — shared between API and legacy Flet."""

from __future__ import annotations

import json
import os
import socket
from datetime import date, datetime
from typing import Any
from urllib.parse import quote_plus

from services.services import AuthService, InventoryService, InvoiceService, SalesService
from utils.qr_signing import restaurant_order_path


def _store_path(org_id: int) -> str:
    os.makedirs("uploads", exist_ok=True)
    return os.path.join("uploads", f"restaurant_ops_org_{org_id}.json")


def _slug(s: str) -> str:
    raw = "".join(ch.lower() if ch.isalnum() else "-" for ch in (s or "").strip())
    while "--" in raw:
        raw = raw.replace("--", "-")
    return raw.strip("-") or "table"


def _to_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _to_float(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _today_str() -> str:
    return date.today().isoformat()


def _next_token(prefix: str, items: list[dict]) -> str:
    day = datetime.now().strftime("%Y%m%d")
    count = sum(1 for it in items if str(it.get("token") or "").startswith(f"{prefix}-{day}-"))
    return f"{prefix}-{day}-{count + 1:03d}"


def _order_url(org_id: int, table_slug: str) -> str:
    """
    Browser URL for the public table menu (React + Flet parity).

    React: /menu/{org}/{slug}?token={sig}
    Also regenerates signed token so QR links work after deploy.
    """
    from utils.qr_signing import sign_restaurant_table

    slug = (table_slug or "").strip()
    sig = sign_restaurant_table(org_id, slug)
    custom = (os.getenv("ZENITH_QR_BASE_URL") or os.getenv("PUBLIC_APP_URL") or "").strip().rstrip("/")
    if custom:
        return f"{custom}/menu/{org_id}/{slug}?token={sig}"
    host_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        host_ip = s.getsockname()[0]
        s.close()
    except OSError:
        pass
    port = os.getenv("VITE_DEV_PORT") or os.getenv("PORT") or "5173"
    return f"http://{host_ip}:{port}/menu/{org_id}/{slug}?token={sig}"


def _legacy_order_path(org_id: int, table_slug: str) -> str:
    """Flet wall-sticker path: restaurant-order/{org}/{slug}/{sig}."""
    return restaurant_order_path(org_id, table_slug)


def _qr_url(order_url: str) -> str:
    return "https://api.qrserver.com/v1/create-qr-code/?size=220x220&data=" + quote_plus(order_url)


def normalize_store(data: dict[str, Any]) -> dict[str, Any]:
    data = dict(data or {})
    if data.get("kitchen_tickets") and not data.get("tickets"):
        data["tickets"] = data.pop("kitchen_tickets")
    data.setdefault("tables", [])
    data.setdefault("tickets", [])
    data.setdefault("client_orders", [])
    data.setdefault("day_menu", {"date": "", "product_ids": []})
    data.setdefault("invoice_by_table", {})
    data.setdefault("settlement_tickets", [])
    data.setdefault("served_items", [])
    data.setdefault("branding", {})
    if isinstance(data.get("day_menu"), list):
        data["day_menu"] = {"date": _today_str(), "product_ids": []}
    return data


class RestaurantService:
    def __init__(
        self,
        auth: AuthService,
        *,
        sales: SalesService | None = None,
        invoices: InvoiceService | None = None,
        inventory: InventoryService | None = None,
    ):
        self._auth = auth
        self._org_id = auth.organization_id
        self._sales = sales
        self._invoices = invoices
        self._inventory = inventory

    def _require_org(self) -> int:
        if not self._org_id:
            raise ValueError("No workspace selected")
        return self._org_id

    def load(self) -> dict[str, Any]:
        oid = self._require_org()
        path = _store_path(oid)
        if not os.path.isfile(path):
            return normalize_store({})
        with open(path, encoding="utf-8") as f:
            return normalize_store(json.load(f) or {})

    def save(self, data: dict[str, Any]) -> dict[str, Any]:
        oid = self._require_org()
        data = normalize_store(data)
        with open(_store_path(oid), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        return data

    def get_day_menu_items(self, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        store = data or self.load()
        day_menu = store.get("day_menu") or {}
        if isinstance(day_menu, list):
            return day_menu
        ids = [_to_int(x) for x in (day_menu.get("product_ids") or [])]
        catalog = {_to_int(i.get("id")): i for i in store.get("served_items", []) if i.get("id")}
        return [catalog[i] for i in ids if i in catalog]

    def get_metrics(self) -> dict[str, Any]:
        store = self.load()
        open_tables = sum(1 for t in store.get("tables", []) if t.get("status") == "occupied")
        open_tickets = sum(1 for t in store.get("tickets", []) if t.get("status") in ("new", "accepted", "in-prep"))
        pending_orders = sum(1 for o in store.get("client_orders", []) if o.get("status") in ("new", "accepted"))
        return {
            "open_tables": open_tables,
            "open_tickets": open_tickets,
            "pending_qr_orders": pending_orders,
            "pending_settlements": sum(1 for s in store.get("settlement_tickets", []) if s.get("status") == "pending"),
        }

    def create_table(self, name: str, seats: int = 0, zone: str = "") -> dict[str, Any]:
        store = self.load()
        table_id = f"tbl-{int(datetime.now().timestamp() * 1000)}"
        slug = _slug(name)
        url = _order_url(self._org_id, slug)
        table = {
            "id": table_id,
            "name": name.strip(),
            "seats": max(0, seats),
            "zone": zone.strip(),
            "section": (zone.strip().lower() or "main"),
            "map_x": 50,
            "map_y": 50,
            "status": "open",
            "updated_at": datetime.now().isoformat(),
            "order_url": url,
            "qr_url": _qr_url(url),
            "slug": slug,
        }
        store["tables"].append(table)
        self.save(store)
        return table

    def set_table_status(self, table_id: str, status: str) -> dict[str, Any]:
        store = self.load()
        for t in store.get("tables", []):
            if str(t.get("id")) == str(table_id):
                t["status"] = status
                t["updated_at"] = datetime.now().isoformat()
                self.save(store)
                return t
        raise ValueError("Table not found")

    def get_table_links(self, table_id: str) -> dict[str, str]:
        store = self.load()
        for t in store.get("tables", []):
            if str(t.get("id")) == str(table_id):
                slug = t.get("slug") or _slug(t.get("name", ""))
                # Always refresh signed URL (Flet regenerates when stale).
                url = _order_url(self._org_id, slug)
                qr = _qr_url(url)
                t["order_url"] = url
                t["qr_url"] = qr
                t["slug"] = slug
                self.save(store)
                return {
                    "order_url": url,
                    "qr_url": qr,
                    "slug": slug,
                    "legacy_path": _legacy_order_path(self._org_id, slug),
                }
        raise ValueError("Table not found")

    def place_staff_order(
        self,
        *,
        table_id: str,
        product_id: int,
        quantity: float = 1,
        note: str = "",
        channel: str = "dine-in",
        sla_minutes: int = 15,
    ) -> dict[str, Any]:
        """Flet ``place_client_qr_order`` — waiter/cashier places a table order."""
        store = self.load()
        table = next((t for t in store.get("tables", []) if str(t.get("id")) == str(table_id)), None)
        if not table:
            raise ValueError("Select table.")
        qty = float(quantity or 0)
        if qty <= 0:
            raise ValueError("Quantity must be greater than zero.")
        sla = int(sla_minutes or 0)
        if sla <= 0:
            raise ValueError("Prep SLA must be greater than zero.")
        prod = next(
            (
                p
                for p in store.get("served_items", [])
                if int(p.get("id") or 0) == int(product_id) and p.get("active", True)
            ),
            None,
        )
        if not prod:
            # Allow ordering from today's menu list (same ids as served items / menu products)
            for item in self.get_day_menu_items(store):
                if int(item.get("id") or 0) == int(product_id):
                    prod = item
                    break
        if not prod:
            raise ValueError("Served item not found.")
        table_name = str(table.get("name") or "Table")
        note_s = (note or "").strip()
        title = f'{table_name}: {qty:g} x {prod.get("name", "Item")}' + (f" — {note_s}" if note_s else "")
        order = {
            "id": f"ord-{int(datetime.now().timestamp() * 1000)}",
            "token": _next_token("ORD", store.get("client_orders", [])),
            "title": title,
            "status": "new",
            "table_id": str(table_id),
            "product_id": int(prod.get("id")),
            "product_name": prod.get("name", "Item"),
            "quantity": qty,
            "unit_price": float(prod.get("price") or 0),
            "note": note_s,
            "channel": (channel or "dine-in").strip() or "dine-in",
            "sla_minutes": sla,
            "source": "staff",
            "created_at": datetime.now().isoformat(),
        }
        store.setdefault("client_orders", []).append(order)
        table["status"] = "occupied"
        table["updated_at"] = datetime.now().isoformat()
        self.save(store)
        return order

    def _ticket_for_order(self, store: dict, order: dict) -> dict | None:
        token = str(order.get("token") or "")
        for tk in store.get("tickets", []):
            if str(tk.get("token") or "") == token:
                return tk
        return None

    def accept_order(self, order_id: str, user_id: int | None = None) -> dict[str, Any]:
        store = self.load()
        order = next((o for o in store.get("client_orders", []) if str(o.get("id")) == str(order_id)), None)
        if not order:
            raise ValueError("Order not found")
        now = datetime.now().isoformat()
        order["status"] = "accepted"
        order["accepted_at"] = now
        tk = self._ticket_for_order(store, order)
        if not tk:
            store["tickets"].append({
                "id": f"tk-{int(datetime.now().timestamp() * 1000)}",
                "token": order.get("token") or _next_token("KOT", store.get("tickets", [])),
                "title": order.get("title", ""),
                "status": "in-prep",
                "table_id": order.get("table_id"),
                "product_id": order.get("product_id"),
                "product_name": order.get("product_name"),
                "quantity": order.get("quantity"),
                "unit_price": order.get("unit_price"),
                "note": order.get("note", ""),
                "source": "qr-client",
                "channel": order.get("channel", "dine-in"),
                "sla_minutes": _to_int(order.get("sla_minutes"), 15),
                "station": "assembly",
                "prep_started_at": now,
            })
        else:
            tk["status"] = "in-prep"
            tk["prep_started_at"] = tk.get("prep_started_at") or now
        if order.get("table_id"):
            self.set_table_status(str(order["table_id"]), "occupied")
        self.save(store)
        return order

    def update_order_status(self, order_id: str, status: str) -> dict[str, Any]:
        store = self.load()
        order = next((o for o in store.get("client_orders", []) if str(o.get("id")) == str(order_id)), None)
        if not order:
            raise ValueError("Order not found")
        tk = self._ticket_for_order(store, order)
        if not tk:
            raise ValueError("Kitchen ticket not found")
        tk["status"] = status
        if status == "ready":
            tk["ready_at"] = datetime.now().isoformat()
        order["status"] = status
        self.save(store)
        return order

    def update_ticket_status(self, ticket_id: str, status: str) -> dict[str, Any]:
        store = self.load()
        ticket = None
        for tk in store.get("tickets", []):
            if str(tk.get("id")) == str(ticket_id):
                tk["status"] = status
                if status == "ready":
                    tk["ready_at"] = datetime.now().isoformat()
                ticket = tk
                break
        if not ticket:
            raise ValueError("Ticket not found")
        if status == "served" and ticket.get("table_id") and self._invoices:
            try:
                self._ensure_draft_invoice_for_table(store, str(ticket["table_id"]))
            except Exception:
                pass
        self.save(store)
        return ticket

    def compose_settlement(self, table_id: str, payment_method: str = "cash") -> dict[str, Any]:
        store = self.load()
        ready = [t for t in store.get("tickets", []) if t.get("table_id") == table_id and t.get("status") in ("ready", "served")]
        if not ready:
            raise ValueError("No ready/served tickets for this table")
        lines, subtotal = [], 0.0
        for tk in ready:
            qty = _to_float(tk.get("quantity"))
            unit = _to_float(tk.get("unit_price"))
            line_total = round(qty * unit, 2)
            subtotal += line_total
            lines.append({"ticket_id": str(tk.get("id")), "name": str(tk.get("product_name") or "Item"), "qty": qty, "unit_price": unit, "line_total": line_total})
        vat = round(subtotal * 0.16, 2)
        table_name = next((t.get("name", "Table") for t in store.get("tables", []) if str(t.get("id")) == str(table_id)), "Table")
        return {
            "id": f"st-{int(datetime.now().timestamp() * 1000)}",
            "table_id": table_id,
            "table_name": table_name,
            "payment_method": payment_method,
            "status": "pending",
            "lines": lines,
            "subtotal": round(subtotal, 2),
            "vat_percent": 16.0,
            "vat_amount": vat,
            "total": round(subtotal + vat, 2),
            "created_at": datetime.now().isoformat(),
        }

    def create_settlement_ticket(self, table_id: str, payment_method: str = "cash") -> dict[str, Any]:
        store = self.load()
        pending = [s for s in store.get("settlement_tickets", []) if s.get("table_id") == table_id and s.get("status") == "pending"]
        if pending:
            raise ValueError("Pending settlement already exists for this table")
        ticket = self.compose_settlement(table_id, payment_method)
        store.setdefault("settlement_tickets", []).append(ticket)
        self.save(store)
        return ticket

    def approve_settlement(self, ticket_id: str, user_id: int | None = None) -> dict[str, Any]:
        """Flet parity: post sales, sync invoice, confirm + mark paid, clear tickets."""
        if not self._sales:
            raise ValueError("Sales service not configured")
        if not self._invoices:
            raise ValueError("Invoice service not configured")
        store = self.load()
        st = next((s for s in store.get("settlement_tickets", []) if str(s.get("id")) == str(ticket_id)), None)
        if not st:
            raise ValueError("Settlement ticket not found")
        table_id = str(st.get("table_id") or "")
        if not table_id:
            raise ValueError("Settlement ticket missing table.")
        posted_count = 0
        skipped_count = 0
        errors: list[str] = []
        for tk in [
            t for t in store.get("tickets", [])
            if str(t.get("table_id")) == table_id and t.get("status") in ("ready", "served")
        ]:
            if tk.get("sale_id"):
                continue
            inv_pid = self._resolve_inventory_product_id(store, tk)
            qty = _to_float(tk.get("quantity"))
            name = str(tk.get("product_name") or "Item")
            if not inv_pid or qty <= 0:
                skipped_count += 1
                continue
            if not self._inventory:
                errors.append("Inventory service not configured.")
                continue
            try:
                sale = self._sales.create_sale(
                    inv_pid,
                    qty,
                    unit_price=_to_float(tk.get("unit_price")) or None,
                    created_by=user_id,
                )
                tk["sale_id"] = getattr(sale, "id", None)
                posted_count += 1
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
                continue
            tk["status"] = "served"
        if errors:
            self.save(store)
            raise ValueError("Settlement blocked: " + "; ".join(errors))
        # Flet Sales cashier desk: refuse approve when nothing posted to inventory sales
        if posted_count <= 0:
            missing = [
                str(t.get("product_name") or t.get("title") or "Item")
                for t in store.get("tickets", [])
                if str(t.get("table_id")) == table_id and t.get("status") in ("ready", "served") and not t.get("sale_id")
            ]
            raise ValueError(
                "No sales were posted. Link served items to Inventory products and ensure stock is available. "
                f"Affected: {', '.join(missing[:4]) if missing else 'ticket items'}."
            )
        self.save(store)
        inv_row, _ = self._sync_table_invoice_lines(store, table_id)
        inv_latest = self._invoices.get_by_id(inv_row.id)
        # Sales already posted SALE-* journals (cash + revenue + COGS). Skip invoice
        # AR/cash journals so restaurant settlement does not double-book GL.
        if str(getattr(inv_latest, "status", "")) == "Draft":
            inv_latest = self._invoices.confirm(inv_latest.id, post_journals=False)
        if str(getattr(inv_latest, "status", "")) == "Confirmed":
            inv_latest = self._invoices.mark_paid(inv_latest.id, post_journals=False)
        store = self.load()
        store["tickets"] = [t for t in store.get("tickets", []) if str(t.get("table_id")) != table_id]
        store.setdefault("invoice_by_table", {}).pop(table_id, None)
        for t in store.get("tables", []):
            if str(t.get("id")) == table_id:
                t["status"] = "cleaning"
                t["updated_at"] = datetime.now().isoformat()
        for x in store.get("settlement_tickets", []):
            if str(x.get("id") or "") == str(ticket_id):
                x["status"] = "approved"
                x["handoff_stage"] = "approved_by_cashier"
                x["approved_at"] = datetime.now().isoformat()
                x["approved_by"] = user_id
                x["invoice_number"] = getattr(inv_latest, "invoice_number", "")
                x["invoice_status"] = getattr(inv_latest, "status", "")
                x["posted_sales"] = posted_count
                x["skipped_unlinked"] = skipped_count
                break
        self.save(store)
        return next(
            (s for s in store.get("settlement_tickets", []) if str(s.get("id")) == str(ticket_id)),
            st,
        )

    def post_ticket_sale(self, ticket_id: str, user_id: int | None = None) -> dict[str, Any]:
        """Flet kitchen 'Post Sale': inventory sale (if linked) + draft invoice line + served."""
        if not self._sales or not self._invoices:
            raise ValueError("Sales/invoice services not configured")
        store = self.load()
        ticket = next((t for t in store.get("tickets", []) if str(t.get("id")) == str(ticket_id)), None)
        if not ticket:
            raise ValueError("Ticket not found")
        qty = _to_float(ticket.get("quantity"))
        if qty <= 0:
            raise ValueError("Ticket is missing product/qty.")
        inv_pid = self._resolve_inventory_product_id(store, ticket)
        sale_id = ticket.get("sale_id")
        if inv_pid and not sale_id:
            sale = self._sales.create_sale(
                inv_pid,
                qty,
                unit_price=_to_float(ticket.get("unit_price")) or None,
                created_by=user_id,
            )
            sale_id = getattr(sale, "id", None)
            ticket["sale_id"] = sale_id
        table_id = str(ticket.get("table_id") or "")
        if table_id and not ticket.get("invoiced"):
            draft_inv = self._ensure_draft_invoice_for_table(store, table_id)
            self._invoices.add_line(
                draft_inv.id,
                int(ticket.get("product_id") or 0),
                str(ticket.get("product_name") or "Menu Item"),
                qty,
                _to_float(ticket.get("unit_price")),
                f'POS {ticket.get("token", "KOT")} • {ticket.get("note", "")}',
            )
            ticket["invoice_id"] = draft_inv.id
            ticket["invoiced"] = True
            for t in store.get("tables", []):
                if str(t.get("id")) == table_id:
                    t["status"] = "occupied"
        ticket["status"] = "served"
        token = ticket.get("token")
        if token:
            for o in store.get("client_orders", []) or []:
                if str(o.get("token") or o.get("id") or "") == str(token):
                    o["status"] = "served"
        self.save(store)
        return {
            "ticket": ticket,
            "sale_id": sale_id,
            "posted_to_sales": bool(inv_pid and sale_id),
            "message": (
                "Served item posted and synced to invoice draft."
                if inv_pid
                else "Order completed and invoiced (not posted to Sales: link this served item to an Inventory product)."
            ),
        }

    def complete_order_and_post_sale(self, order_id: str, user_id: int | None = None) -> dict[str, Any]:
        """Flet QR 'Collect Payment & Post Sale'."""
        store = self.load()
        order = next(
            (o for o in store.get("client_orders", []) if str(o.get("id") or o.get("token") or "") == str(order_id)),
            None,
        )
        if not order:
            raise ValueError("Order not found")
        token = str(order.get("token") or order.get("id") or "")
        ticket = next(
            (t for t in store.get("tickets", []) if str(t.get("token") or "") == token or str(t.get("id")) == str(order_id)),
            None,
        )
        if not ticket:
            raise ValueError("Kitchen ticket not found for this order.")
        return self.post_ticket_sale(str(ticket.get("id")), user_id=user_id)

    def _resolve_inventory_product_id(self, store: dict[str, Any], ticket: dict[str, Any]) -> int | None:
        """Map kitchen/ticket line to inventory SKU (Flet parity)."""
        linked = _to_int(ticket.get("inventory_product_id"), 0)
        if linked > 0:
            return linked
        menu_id = _to_int(ticket.get("product_id"), 0)
        if menu_id <= 0:
            return None
        for collection in ("served_items", "menu_items"):
            for item in store.get(collection, []) or []:
                if _to_int(item.get("id")) == menu_id:
                    inv = _to_int(item.get("inventory_product_id"), 0)
                    return inv if inv > 0 else None
        return None

    def add_served_item(
        self,
        name: str,
        price: float,
        station: str = "assembly",
        image_url: str = "",
        inventory_product_id: int | None = None,
    ) -> dict[str, Any]:
        store = self.load()
        item_id = max([_to_int(i.get("id")) for i in store.get("served_items", [])] + [0]) + 1
        item = {
            "id": item_id,
            "name": name.strip(),
            "price": price,
            "station": station,
            "active": True,
            "image_url": (image_url or "").strip(),
        }
        if inventory_product_id is not None:
            item["inventory_product_id"] = int(inventory_product_id)
        store.setdefault("served_items", []).append(item)
        self.save(store)
        return item

    def update_served_item(
        self,
        item_id: int,
        *,
        name: str | None = None,
        price: float | None = None,
        station: str | None = None,
        active: bool | None = None,
        image_url: str | None = None,
        inventory_product_id: int | None = None,
    ) -> dict[str, Any]:
        store = self.load()
        for item in store.get("served_items", []):
            if _to_int(item.get("id")) == int(item_id):
                if name is not None:
                    item["name"] = name.strip()
                if price is not None:
                    item["price"] = float(price)
                if station is not None:
                    item["station"] = station.strip() or "assembly"
                if active is not None:
                    item["active"] = bool(active)
                if image_url is not None:
                    item["image_url"] = image_url.strip()
                if inventory_product_id is not None:
                    item["inventory_product_id"] = int(inventory_product_id)
                self.save(store)
                return item
        raise ValueError("Served item not found")

    def delete_served_item(self, item_id: int) -> None:
        store = self.load()
        store["served_items"] = [
            i for i in store.get("served_items", []) if _to_int(i.get("id")) != int(item_id)
        ]
        menu = store.setdefault("day_menu", {"date": _today_str(), "product_ids": []})
        if isinstance(menu, dict):
            menu["product_ids"] = [
                x for x in menu.get("product_ids", []) if _to_int(x) != int(item_id)
            ]
        self.save(store)

    def clear_day_menu(self) -> dict[str, Any]:
        store = self.load()
        store["day_menu"] = {"date": _today_str(), "product_ids": []}
        self.save(store)
        return store["day_menu"]

    def create_manual_ticket(
        self,
        product_name: str,
        quantity: float,
        unit_price: float,
        *,
        station: str = "assembly",
        table_id: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        store = self.load()
        ticket = {
            "id": f"tk-{int(datetime.now().timestamp() * 1000)}",
            "token": _next_token("KOT", store.get("tickets", [])),
            "title": product_name.strip(),
            "status": "in-prep",
            "table_id": table_id,
            "product_name": product_name.strip(),
            "quantity": _to_float(quantity, 1),
            "unit_price": _to_float(unit_price),
            "note": (note or "").strip(),
            "source": "manual",
            "station": station or "assembly",
            "prep_started_at": datetime.now().isoformat(),
        }
        store.setdefault("tickets", []).append(ticket)
        if table_id:
            for t in store.get("tables", []):
                if str(t.get("id")) == str(table_id):
                    t["status"] = "occupied"
                    t["updated_at"] = datetime.now().isoformat()
        self.save(store)
        return ticket

    def update_table_layout(
        self,
        table_id: str,
        *,
        map_x: int | None = None,
        map_y: int | None = None,
        zone: str | None = None,
    ) -> dict[str, Any]:
        store = self.load()
        for t in store.get("tables", []):
            if str(t.get("id")) == str(table_id):
                if map_x is not None:
                    t["map_x"] = max(0, min(100, int(map_x)))
                if map_y is not None:
                    t["map_y"] = max(0, min(100, int(map_y)))
                if zone is not None:
                    t["zone"] = zone.strip()
                    t["section"] = (zone.strip().lower() or "main")
                t["updated_at"] = datetime.now().isoformat()
                self.save(store)
                return t
        raise ValueError("Table not found")

    def clear_table_tickets(self, table_id: str) -> dict[str, Any]:
        """Remove kitchen tickets for a table and mark it cleaning (Flet parity)."""
        store = self.load()
        table = next((t for t in store.get("tables", []) if str(t.get("id")) == str(table_id)), None)
        if not table:
            raise ValueError("Table not found")
        store["tickets"] = [
            t for t in store.get("tickets", []) if str(t.get("table_id")) != str(table_id)
        ]
        table["status"] = "cleaning"
        table["updated_at"] = datetime.now().isoformat()
        self.save(store)
        return {"message": "Table tickets cleared", "table": table}

    def close_table(self, table_id: str, payment_method: str = "cash") -> dict[str, Any]:
        """Flet restaurant_view close_table_tab: invoice sync + confirm/paid + clear tickets.

        Does NOT post inventory sales (that is settlement/cashier approve). payment_method
        is recorded for messaging parity only.
        """
        if not self._invoices:
            raise ValueError("Invoice service not configured")
        store = self.load()
        table = next((t for t in store.get("tables", []) if str(t.get("id")) == str(table_id)), None)
        if not table:
            raise ValueError("Table not found")
        ready_served = [
            t for t in store.get("tickets", [])
            if str(t.get("table_id")) == str(table_id) and t.get("status") in ("ready", "served")
        ]
        if not ready_served:
            raise ValueError("No ready/served tickets for this table.")
        inv_row, _ = self._sync_table_invoice_lines(store, table_id)
        inv_latest = self._invoices.get_by_id(inv_row.id)
        if str(getattr(inv_latest, "status", "")) == "Draft":
            inv_latest = self._invoices.confirm(inv_latest.id)
        if str(getattr(inv_latest, "status", "")) == "Confirmed":
            inv_latest = self._invoices.mark_paid(inv_latest.id)
        store = self.load()
        store["tickets"] = [t for t in store.get("tickets", []) if str(t.get("table_id")) != str(table_id)]
        store.setdefault("invoice_by_table", {}).pop(table_id, None)
        table = next((t for t in store.get("tables", []) if str(t.get("id")) == str(table_id)), table)
        table["status"] = "cleaning"
        table["updated_at"] = datetime.now().isoformat()
        # Drop pending settlements for this table (tab closed via invoice path)
        store["settlement_tickets"] = [
            s for s in store.get("settlement_tickets", [])
            if str(s.get("table_id") or "") != str(table_id)
        ]
        self.save(store)
        return {
            "table": table,
            "invoice_number": getattr(inv_latest, "invoice_number", ""),
            "invoice_status": getattr(inv_latest, "status", ""),
            "payment_method": payment_method,
            "message": (
                f"Table {table.get('name', '')} closed via {payment_method}: "
                f"{getattr(inv_latest, 'invoice_number', '')} marked {getattr(inv_latest, 'status', '')}."
            ),
        }

    def _table_name(self, store: dict[str, Any], table_id: str) -> str:
        for t in store.get("tables", []):
            if str(t.get("id")) == str(table_id):
                return str(t.get("name") or "Table")
        return "Table"

    def _ensure_draft_invoice_for_table(self, store: dict[str, Any], table_id: str):
        if not self._invoices:
            raise ValueError("Invoice service not configured")
        inv_map = store.setdefault("invoice_by_table", {})
        iid = inv_map.get(table_id)
        uid = getattr(self._auth.current_user, "id", None)
        if iid:
            try:
                existing = self._invoices.get_by_id(int(iid))
                if str(getattr(existing, "status", "")) == "Draft":
                    return existing
            except Exception:
                pass
        inv_row = self._invoices.create_invoice(
            customer_name=f"Walk-in ({self._table_name(store, table_id)})",
            customer_email="",
            customer_address="Restaurant floor",
            vat_percent=16.0,
            notes=f"Restaurant POS tab for {self._table_name(store, table_id)}",
            created_by=uid,
        )
        inv_map[table_id] = inv_row.id
        self.save(store)
        return inv_row

    def _sync_table_invoice_lines(self, store: dict[str, Any], table_id: str) -> tuple[Any, int]:
        table_tickets = [
            t for t in store.get("tickets", [])
            if str(t.get("table_id")) == str(table_id) and t.get("status") in ("ready", "served")
        ]
        if not table_tickets:
            raise ValueError("No ready/served tickets for this table.")
        inv_row = self._ensure_draft_invoice_for_table(store, table_id)
        added = 0
        for tk in table_tickets:
            if tk.get("invoiced"):
                continue
            inv_row = self._invoices.add_line(
                inv_row.id,
                int(tk.get("product_id") or 0),
                tk.get("product_name") or "Menu Item",
                float(tk.get("quantity") or 1),
                float(tk.get("unit_price") or 0),
                tk.get("note") or "",
            )
            tk["invoiced"] = True
            tk["invoice_id"] = inv_row.id
            added += 1
        self.save(store)
        return inv_row, added

    def get_table_close_preview(self, table_id: str) -> dict[str, Any]:
        store = self.load()
        ready_served = [
            t for t in store.get("tickets", [])
            if str(t.get("table_id")) == str(table_id) and t.get("status") in ("ready", "served")
        ]
        if not ready_served:
            raise ValueError("No ready/served tickets for this table.")
        draft_subtotal = 0.0
        vat_percent = 16.0
        inv_id = store.setdefault("invoice_by_table", {}).get(table_id)
        if inv_id and self._invoices:
            try:
                inv_prev = self._invoices.get_by_id(int(inv_id))
                if str(getattr(inv_prev, "status", "")) == "Draft":
                    draft_subtotal = float(getattr(inv_prev, "subtotal", 0) or 0)
                    vat_percent = float(getattr(inv_prev, "vat_percent", 16) or 16)
            except Exception:
                pass
        unsynced = [t for t in ready_served if not t.get("invoiced")]

        def ticket_amount(t: dict) -> float:
            return round(float(t.get("quantity") or 1) * float(t.get("unit_price") or 0), 2)

        unsynced_subtotal = round(sum(ticket_amount(t) for t in unsynced), 2)
        next_subtotal = round(draft_subtotal + unsynced_subtotal, 2)
        next_vat = round(next_subtotal * vat_percent / 100.0, 2)
        return {
            "table_id": table_id,
            "table_name": self._table_name(store, table_id),
            "subtotal": next_subtotal,
            "vat_percent": vat_percent,
            "vat_amount": next_vat,
            "total": round(next_subtotal + next_vat, 2),
            "unsynced_count": len(unsynced),
        }

    def reconcile_invoice_sync(self) -> dict[str, Any]:
        if not self._invoices:
            return {"changed": False}
        store = self.load()
        changed = False
        inv_map = store.setdefault("invoice_by_table", {})
        for table_id, iid in list(inv_map.items()):
            try:
                inv_obj = self._invoices.get_by_id(int(iid))
            except Exception:
                inv_map.pop(table_id, None)
                changed = True
                continue
            status = str(getattr(inv_obj, "status", "") or "")
            if status in ("Paid", "Cancelled"):
                before = len(store.get("tickets", []))
                store["tickets"] = [
                    t for t in store.get("tickets", [])
                    if str(t.get("table_id") or "") != str(table_id)
                ]
                if len(store["tickets"]) != before:
                    changed = True
                inv_map.pop(table_id, None)
                for tb in store.get("tables", []):
                    if str(tb.get("id") or "") == str(table_id):
                        tb["status"] = "cleaning"
                        tb["updated_at"] = datetime.now().isoformat()
                        changed = True
        if changed:
            self.save(store)
        return {"changed": changed}

    def sync_table_invoice(self, table_id: str) -> dict[str, Any]:
        store = self.load()
        inv_row, added = self._sync_table_invoice_lines(store, table_id)
        inv = self._invoices.get_by_id(inv_row.id) if self._invoices else inv_row
        return {
            "invoice_id": inv.id,
            "invoice_number": inv.invoice_number,
            "status": inv.status,
            "total": float(getattr(inv, "total", 0) or 0),
            "lines_added": added,
        }

    def get_shift_report(self) -> dict[str, Any]:
        store = self.load()
        metrics = self.get_metrics()
        approved = [
            s for s in store.get("settlement_tickets", [])
            if s.get("status") == "approved"
        ]
        total_sales = round(sum(_to_float(s.get("total")) for s in approved), 2)
        by_method: dict[str, float] = {}
        for s in approved:
            m = str(s.get("payment_method") or "cash")
            by_method[m] = round(by_method.get(m, 0) + _to_float(s.get("total")), 2)
        return {
            **metrics,
            "approved_settlements": len(approved),
            "shift_sales_total": total_sales,
            "sales_by_method": by_method,
            "open_tables_list": [
                t for t in store.get("tables", []) if t.get("status") not in ("open",)
            ],
        }

    def add_to_day_menu(self, product_id: int) -> dict[str, Any]:
        store = self.load()
        menu = store.setdefault("day_menu", {"date": _today_str(), "product_ids": []})
        if menu.get("date") != _today_str():
            menu["date"] = _today_str()
            menu["product_ids"] = []
        ids = [_to_int(x) for x in menu.get("product_ids", [])]
        if product_id not in ids:
            ids.append(product_id)
        menu["product_ids"] = ids
        self.save(store)
        return menu

    def get_ready_board(self) -> dict[str, Any]:
        store = self.load()
        ready = [t for t in store.get("tickets", []) if t.get("status") == "ready"]
        served = [t for t in store.get("tickets", []) if t.get("status") == "served"][-10:]
        return {"ready": ready, "recently_served": served}
