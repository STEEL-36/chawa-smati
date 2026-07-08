import json
import os
import csv
import shutil
import socket
import asyncio
from datetime import datetime
from typing import Callable
from urllib.parse import quote_plus

import flet as ft

from services.services import InventoryService, SalesService, InvoiceService
from ui.flet_files import csv_rows_to_bytes, pick_needs_file_bytes, save_file_needs_src_bytes
from ui.direct_upload import (
    direct_upload_enabled,
    open_direct_upload_bridge,
    create_upload_session,
)
from utils.file_limits import IMAGE_MAX_BYTES
from utils.storage import resolve_stored_path
from ui.theme import (
    P,
    PRIMARY,
    GREEN,
    AMBER,
    BLUE,
    RED,
    field,
    section_title,
    divider,
    btn_primary,
    table_header,
    status_badge,
    panel,
    themed_dropdown,
)


def _slug(s: str) -> str:
    raw = "".join(ch.lower() if ch.isalnum() else "-" for ch in (s or "").strip())
    while "--" in raw:
        raw = raw.replace("--", "-")
    return raw.strip("-") or "table"


def _store_path(org_id: int) -> str:
    os.makedirs("uploads", exist_ok=True)
    return os.path.join("uploads", f"restaurant_ops_org_{org_id}.json")


def _food_image_dir(org_id: int) -> str:
    d = os.path.join("uploads", f"restaurant_food_org_{org_id}")
    os.makedirs(d, exist_ok=True)
    return d


def _load_store(org_id: int) -> dict:
    path = _store_path(org_id)
    if not os.path.exists(path):
        return {
            "tables": [],
            "tickets": [],
            "client_orders": [],
            "day_menu": {"date": "", "product_ids": []},
            "invoice_by_table": {},
            "settlement_tickets": [],
            "served_items": [],
            "branding": {},
        }
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("tables", [])
                data.setdefault("tickets", [])
                data.setdefault("client_orders", [])
                data.setdefault("day_menu", {"date": "", "product_ids": []})
                data.setdefault("invoice_by_table", {})
                data.setdefault("settlement_tickets", [])
                data.setdefault("served_items", [])
                data.setdefault("branding", {})
                return data
    except Exception:
        pass
    return {
        "tables": [],
        "tickets": [],
        "client_orders": [],
        "day_menu": {"date": "", "product_ids": []},
        "invoice_by_table": {},
        "settlement_tickets": [],
        "served_items": [],
        "branding": {},
    }


def _save_store(org_id: int, data: dict) -> None:
    with open(_store_path(org_id), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def build_restaurant_ops(
    inv: InventoryService,
    sales: SalesService,
    inv_svc: InvoiceService,
    page: ft.Page,
    org_id: int,
    business_name: str,
    current_user_id: int | None = None,
    current_user_role: str | None = None,
    on_navigate: Callable[[str], None] | None = None,
) -> ft.Column:
    data = _load_store(org_id)

    def _to_int(v, default=0) -> int:
        try:
            return int(v)
        except Exception:
            return default

    def _to_float(v, default=0.0) -> float:
        try:
            return float(v)
        except Exception:
            return default

    def _normalize_store() -> None:
        data.setdefault("tables", [])
        data.setdefault("tickets", [])
        data.setdefault("client_orders", [])
        data.setdefault("day_menu", {"date": "", "product_ids": []})
        data.setdefault("invoice_by_table", {})
        data.setdefault("settlement_tickets", [])
        data.setdefault("served_items", [])
        data.setdefault("branding", {})

        clean_tables = []
        for idx, t in enumerate(data.get("tables", [])):
            if not isinstance(t, dict):
                continue
            table_id = str(t.get("id") or f"tbl-safe-{idx}")
            clean_tables.append(
                {
                    "id": table_id,
                    "name": str(t.get("name") or f"Table {idx+1}"),
                    "seats": _to_int(t.get("seats", 0), 0),
                    "zone": str(t.get("zone") or ""),
                    "section": str(t.get("section") or "main"),
                    "map_x": _to_int(t.get("map_x", 50), 50),
                    "map_y": _to_int(t.get("map_y", 50), 50),
                    "status": str(t.get("status") or "open"),
                    "updated_at": t.get("updated_at"),
                    "order_url": str(t.get("order_url") or ""),
                    "qr_url": str(t.get("qr_url") or ""),
                }
            )
        data["tables"] = clean_tables

        clean_served = []
        for idx, s in enumerate(data.get("served_items", [])):
            if not isinstance(s, dict):
                continue
            clean_served.append(
                {
                    **s,
                    "id": _to_int(s.get("id"), idx + 1),
                    "name": str(s.get("name") or f"Item {idx+1}"),
                    "price": _to_float(s.get("price", 0), 0.0),
                    "active": bool(s.get("active", True)),
                }
            )
        data["served_items"] = clean_served

    _normalize_store()
    err_t = ft.Text("", color=RED, size=12)
    ok_t = ft.Text("", color=GREEN, size=12)

    def _guard_action(fn, label: str):
        def wrapped(e):
            try:
                return fn(e)
            except Exception as ex:
                err_t.value = f"{label} failed: {ex}"
                ok_t.value = ""
                page.update()
                return None
        return wrapped

    tables_col = ft.Column(spacing=6)
    tickets_col = ft.Column(spacing=6)
    orders_col = ft.Column(spacing=6)
    menu_col = ft.Column(spacing=6)
    served_items_col = ft.Column(spacing=6)

    f_table = field("Table Name", "e.g. Table 7", expand=False, width=180)
    f_seats = field("Seats", "e.g. 4", keyboard=ft.KeyboardType.NUMBER, expand=False, width=100)
    f_zone = field("Zone", "e.g. Patio", expand=False, width=140)
    served_name = field("Served Item Name", "e.g. Chicken Burger", expand=False, width=220)
    served_price = field("Menu Price", "0.00", keyboard=ft.KeyboardType.NUMBER, expand=False, width=130)
    served_image = field("Food Image URL", "https://.../burger.jpg", expand=True)
    served_file_t = ft.Text("No image selected.", color=P("muted"), size=11)
    served_image_session = {"session_id": None, "token": None}
    served_station_dd = themed_dropdown(
        label="Default Station",
        options=[
            ft.DropdownOption("assembly"),
            ft.DropdownOption("grill"),
            ft.DropdownOption("fryer"),
            ft.DropdownOption("drinks"),
            ft.DropdownOption("dessert"),
        ],
        value="assembly",
        expand=False,
        width=150,
    )
    served_inventory_dd = themed_dropdown(
        label="Inventory Link",
        options=[],
        value="",
        expand=False,
        width=240,
    )
    map_table_dd = themed_dropdown(label="Table for Layout", options=[], expand=False, width=220)
    map_section_dd = themed_dropdown(
        label="Section",
        options=[
            ft.DropdownOption("main"),
            ft.DropdownOption("patio"),
            ft.DropdownOption("bar"),
            ft.DropdownOption("drive-thru"),
        ],
        value="main",
        expand=False,
        width=140,
    )
    map_x = field("X (%)", "50", keyboard=ft.KeyboardType.NUMBER, expand=False, width=110)
    map_y = field("Y (%)", "50", keyboard=ft.KeyboardType.NUMBER, expand=False, width=110)
    floor_filter_dd = themed_dropdown(
        label="Floor Filter",
        options=[
            ft.DropdownOption("all"),
            ft.DropdownOption("main"),
            ft.DropdownOption("patio"),
            ft.DropdownOption("bar"),
            ft.DropdownOption("drive-thru"),
        ],
        value="all",
        expand=False,
        width=160,
    )
    settlement_method_dd = themed_dropdown(
        label="Payment Method",
        options=[
            ft.DropdownOption("cash"),
            ft.DropdownOption("card"),
            ft.DropdownOption("mobile-money"),
            ft.DropdownOption("mixed"),
        ],
        value="cash",
        expand=False,
        width=170,
    )

    f_ticket = field("Kitchen Note", "Optional kitchen note")
    f_ticket_qty = field("Qty", "1", keyboard=ft.KeyboardType.NUMBER, expand=False, width=90)
    table_dd = themed_dropdown(label="Table", options=[], expand=False, width=180)
    product_dd = themed_dropdown(label="Menu Item", options=[], expand=True)
    order_product_dd = themed_dropdown(label="Client Menu Item", options=[], expand=True)
    order_table_dd = themed_dropdown(label="Client Table", options=[], expand=False, width=180)
    order_qty = field("Qty", "1", keyboard=ft.KeyboardType.NUMBER, expand=False, width=90)
    order_channel_dd = themed_dropdown(
        label="Channel",
        options=[
            ft.DropdownOption("dine-in"),
            ft.DropdownOption("takeaway"),
            ft.DropdownOption("delivery"),
        ],
        value="dine-in",
        expand=False,
        width=140,
    )
    prep_sla = field("Prep SLA (min)", "15", keyboard=ft.KeyboardType.NUMBER, expand=False, width=130)
    order_note = field("Client Note", "Optional")
    menu_pick_dd = themed_dropdown(label="Add to Today's Menu", options=[], expand=True)
    status_dd = themed_dropdown(
        label="Status",
        options=[
            ft.DropdownOption("new"),
            ft.DropdownOption("in-prep"),
            ft.DropdownOption("ready"),
        ],
        value="new",
        expand=False,
        width=140,
    )
    station_dd = themed_dropdown(
        label="Station",
        options=[
            ft.DropdownOption("assembly"),
            ft.DropdownOption("grill"),
            ft.DropdownOption("fryer"),
            ft.DropdownOption("drinks"),
            ft.DropdownOption("dessert"),
        ],
        value="assembly",
        expand=False,
        width=140,
    )
    station_filter_dd = themed_dropdown(
        label="Kitchen View",
        options=[
            ft.DropdownOption("all"),
            ft.DropdownOption("assembly"),
            ft.DropdownOption("grill"),
            ft.DropdownOption("fryer"),
            ft.DropdownOption("drinks"),
            ft.DropdownOption("dessert"),
        ],
        value="all",
        expand=False,
        width=160,
    )
    shift_opening = field("Opening Cash", "0.00", keyboard=ft.KeyboardType.NUMBER, expand=False, width=140)
    shift_paid_out = field("Paid Out", "0.00", keyboard=ft.KeyboardType.NUMBER, expand=False, width=130)
    shift_actual = field("Actual Cash", "0.00", keyboard=ft.KeyboardType.NUMBER, expand=False, width=140)
    shift_note = field("Manager Note", "Optional note for shift close", expand=True)

    shift_summary_t = ft.Text("", color=P("muted"), size=12)
    sync_status_t = ft.Text("Invoice sync: idle", color=P("muted"), size=11)
    pending_export = {"rows": None}
    waiter_alert_t = ft.Text("", color=AMBER, size=12)
    ready_board_col = ft.Column(spacing=6)
    floor_map_col = ft.Column(spacing=8)
    settlement_table_dd = themed_dropdown(label="Settlement Table", options=[], expand=False, width=220)
    settlement_tickets_col = ft.Column(spacing=6)
    settlement_history_col = ft.Column(spacing=6)

    role = (current_user_role or "").strip().lower()
    ROLE_RESTAURANT_PERMS = {
        "admin": {
            "catalog", "catalog_manage", "menu", "menu_manage", "qr_orders",
            "tables", "floor", "kitchen", "kitchen_manage", "settlement", "shift",
        },
        "manager": {
            "catalog", "catalog_manage", "menu", "menu_manage", "qr_orders",
            "tables", "floor", "kitchen", "kitchen_manage", "settlement", "shift",
        },
        "sales": {"menu", "qr_orders", "kitchen", "kitchen_manage", "settlement"},
        "inventory": {"catalog", "catalog_manage", "menu", "menu_manage"},
        "restaurant_cashier": {"qr_orders", "settlement"},
        "restaurant_waiter": {"qr_orders", "tables"},
        "restaurant_kitchen": {"kitchen"},
    }
    perms = ROLE_RESTAURANT_PERMS.get(role, {"menu"})

    def can(p: str) -> bool:
        return p in perms

    def is_admin() -> bool:
        return role == "admin"

    def _sync_client_order_status(order_token: str | None, new_status: str) -> None:
        token = str(order_token or "").strip()
        if not token:
            return
        now_iso = datetime.now().isoformat()
        for x in data.get("client_orders", []):
            if str(x.get("token") or "") == token:
                x["status"] = new_status
                x["updated_at"] = now_iso
                break

    def _food_image_ready_uri(ready: dict) -> str:
        url = (ready.get("public_url") or ready.get("thumbnail_url") or "").strip()
        if url:
            return url
        stored = (ready.get("stored_uri") or "").strip()
        if stored:
            local = resolve_stored_path(stored)
            return local if local else stored
        return ""

    def _store_food_image(source_path: str, item_name: str) -> str:
        from utils.upload_service import get_upload_service

        ready = get_upload_service().ingest_local_file(
            organization_id=org_id,
            user_id=current_user_id,
            source_path=source_path,
            category="image",
            metadata={"item_name": item_name},
        )
        ready = get_upload_service().wait_ready(ready["id"], timeout_seconds=60.0)
        uri = _food_image_ready_uri(ready)
        if not uri:
            raise ValueError("Image upload failed.")
        return uri

    def _store_food_image_bytes(file_bytes: bytes, original_name: str, item_name: str) -> str:
        from utils.upload_service import get_upload_service

        ready = get_upload_service().ingest_bytes(
            organization_id=org_id,
            user_id=current_user_id,
            file_bytes=file_bytes,
            file_name=original_name or "food.png",
            category="image",
            metadata={"item_name": item_name},
        )
        ready = get_upload_service().wait_ready(ready["id"], timeout_seconds=60.0)
        uri = _food_image_ready_uri(ready)
        if not uri:
            raise ValueError("Image upload failed.")
        return uri

    def _store_food_image_from_session(session_id: int, token: str) -> str:
        from utils.upload_service import get_upload_service

        svc = get_upload_service()
        current = svc.get_session(session_id, token=token)
        if not current:
            raise ValueError("Upload session not found.")
        if current.get("status") == "uploaded":
            svc._enqueue_processing(session_id)
        ready = svc.wait_ready(session_id, timeout_seconds=60.0)
        if ready.get("status") != "ready":
            raise ValueError(ready.get("error_message") or "Image upload not ready.")
        uri = _food_image_ready_uri(ready)
        if not uri:
            raise ValueError("Image upload failed.")
        return uri

    def _order_url(table_slug: str) -> str:
        from utils.qr_signing import restaurant_order_path

        path = restaurant_order_path(org_id, table_slug)
        custom = (os.getenv("ZENITH_QR_BASE_URL") or "").strip().rstrip("/")
        if custom:
            return f"{custom}/{path}"
        host_ip = "127.0.0.1"
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            host_ip = s.getsockname()[0]
            s.close()
        except Exception:
            pass
        port = os.getenv("PORT") or os.getenv("BIZTRACK_PORT") or "8080"
        return f"http://{host_ip}:{port}/{path}"

    def _qr_url(order_url: str) -> str:
        return (
            "https://api.qrserver.com/v1/create-qr-code/?size=220x220&data="
            + quote_plus(order_url)
        )

    def _table_status_color(status: str) -> str:
        if status == "occupied":
            return AMBER
        if status == "cleaning":
            return BLUE
        return GREEN

    def _station_color(st: str) -> str:
        if st == "grill":
            return RED
        if st == "fryer":
            return AMBER
        if st == "drinks":
            return BLUE
        if st == "dessert":
            return PRIMARY
        return GREEN

    def _ticket_amount(ticket: dict) -> float:
        try:
            return round(float(ticket.get("quantity") or 0) * float(ticket.get("unit_price") or 0), 2)
        except Exception:
            return 0.0

    def _served_items(active_only: bool = False) -> list[dict]:
        out = data.get("served_items", [])
        if active_only:
            return [x for x in out if x.get("active", True)]
        return out

    def _served_by_id(item_id: int | None) -> dict | None:
        if not item_id:
            return None
        target = _to_int(item_id, 0)
        return next((x for x in _served_items() if _to_int(x.get("id", 0), 0) == target), None)

    def _resolve_inventory_product_id(ticket: dict) -> int | None:
        served = _served_by_id(_to_int(ticket.get("product_id"), 0))
        linked_id = _to_int((served or {}).get("inventory_product_id"), 0)
        if linked_id > 0:
            return linked_id
        try:
            t_name = str(ticket.get("product_name") or "").strip().lower()
            for p in inv.get_all():
                pid = _to_int(getattr(p, "id", 0), 0)
                p_name = str(getattr(p, "name", "") or "").strip().lower()
                if pid and (p_name == t_name):
                    return pid
        except Exception:
            pass
        return None

    def _food_image(src: str | None, width: int = 56, height: int = 56) -> ft.Control:
        if src and str(src).strip():
            return ft.Image(
                src=str(src).strip(),
                width=width,
                height=height,
                fit="cover",
                border_radius=8,
            )
        return ft.Container(
            width=width,
            height=height,
            border_radius=8,
            bgcolor=P("accent"),
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(ft.Icons.FASTFOOD_OUTLINED, color=P("muted"), size=18),
        )

    kpi_tables = ft.Text("", color=P("text"), size=14)
    kpi_tickets = ft.Text("", color=P("text"), size=14)
    kpi_orders = ft.Text("", color=P("text"), size=14)

    def refresh_metrics():
        _reconcile_invoice_sync()
        all_sales = sales.get_all()
        today = datetime.now().date()
        today_sales = [s for s in all_sales if getattr(s, "created_at", None) and s.created_at.date() == today]
        counts = (
            len(data["tables"]),
            len([t for t in data["tickets"] if t.get("status") not in ("ready", "served", "void", "comp")]),
            len(today_sales),
        )
        pending_client = len([o for o in data["client_orders"] if o.get("status") == "new"])
        waiter_alert_t.value = f"Waiter notifications pending: {pending_client}"
        waiter_alert_t.color = RED if pending_client > 0 else GREEN
        kpi_tables.value = f"QR Tables: {counts[0]}"
        kpi_tickets.value = f"Open Kitchen Tickets: {counts[1]}"
        kpi_orders.value = f"Today's Orders (Sales): {counts[2]}"
        return counts

    def _today_str() -> str:
        return datetime.now().date().isoformat()

    def _next_token(prefix: str, items: list[dict]) -> str:
        day = datetime.now().strftime("%Y%m%d")
        c = 0
        for it in items:
            tok = str(it.get("token") or "")
            if tok.startswith(f"{prefix}-{day}-"):
                c += 1
        return f"{prefix}-{day}-{c + 1:03d}"

    def _mins_since(ts: str | None) -> int | None:
        if not ts:
            return None
        try:
            return int((datetime.now() - datetime.fromisoformat(ts)).total_seconds() // 60)
        except Exception:
            return None

    def _table_name(table_id: str | None) -> str:
        if not table_id:
            return "Walk-in"
        t = next((x for x in data["tables"] if str(x.get("id") or "") == str(table_id)), None)
        return t.get("name", "Walk-in") if t else "Walk-in"

    def _compose_settlement_ticket(table_id: str, payment_method: str) -> dict:
        ready_served = [
            t for t in data["tickets"]
            if t.get("table_id") == table_id and t.get("status") in ("ready", "served")
        ]
        if not ready_served:
            raise ValueError("No ready/served tickets for this table.")
        lines = []
        subtotal = 0.0
        for tk in ready_served:
            qty = _to_float(tk.get("quantity"), 0.0)
            unit_price = _to_float(tk.get("unit_price"), 0.0)
            line_total = round(qty * unit_price, 2)
            subtotal += line_total
            lines.append(
                {
                    "ticket_id": str(tk.get("id") or ""),
                    "name": str(tk.get("product_name") or tk.get("title") or "Item"),
                    "qty": qty,
                    "unit_price": unit_price,
                    "line_total": line_total,
                }
            )
        vat_percent = 16.0
        vat_amount = round(subtotal * vat_percent / 100.0, 2)
        total = round(subtotal + vat_amount, 2)
        return {
            "id": f"st-{int(datetime.now().timestamp() * 1000)}",
            "table_id": table_id,
            "table_name": _table_name(table_id),
            "payment_method": payment_method or "cash",
            "status": "pending",
            "lines": lines,
            "subtotal": round(subtotal, 2),
            "vat_percent": vat_percent,
            "vat_amount": vat_amount,
            "total": total,
            "created_at": datetime.now().isoformat(),
            "created_by": current_user_id,
            "handoff_stage": "sent_by_waiter",
        }

    def refresh_settlement_tickets():
        settlement_tickets_col.controls.clear()
        rows = [x for x in data.get("settlement_tickets", []) if str(x.get("status") or "") == "pending"]
        if not rows:
            settlement_tickets_col.controls.append(ft.Text("No pending payment tickets.", color=P("muted"), size=12))
            return
        settlement_tickets_col.controls.append(
            table_header(
                [
                    ft.Text("Ticket", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=4),
                    ft.Text("Amount", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Method", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Action", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=3),
                ]
            )
        )
        for st in rows:
            details = ", ".join(
                [f'{ln.get("name","Item")} x {int(_to_float(ln.get("qty"), 0.0))}' for ln in st.get("lines", [])[:3]]
            )
            if len(st.get("lines", [])) > 3:
                details += " ..."

            def _approve_settlement(ticket_obj: dict):
                def fn(_):
                    try:
                        table_id = str(ticket_obj.get("table_id") or "")
                        if not table_id:
                            raise ValueError("Settlement ticket missing table.")
                        table_tickets = [
                            t for t in data["tickets"]
                            if t.get("table_id") == table_id and t.get("status") in ("ready", "served")
                        ]
                        posted_count = 0
                        skipped_count = 0
                        for tk in table_tickets:
                            if tk.get("sale_id"):
                                continue
                            qty = _to_float(tk.get("quantity"), 0.0)
                            inv_pid = _resolve_inventory_product_id(tk)
                            if not inv_pid or qty <= 0:
                                skipped_count += 1
                                continue
                            sale_row = sales.create_sale(
                                inv_pid,
                                qty,
                                unit_price=float(tk.get("unit_price") or 0) or None,
                                created_by=current_user_id,
                            )
                            tk["sale_id"] = getattr(sale_row, "id", None)
                            posted_count += 1
                        inv_row, _ = _sync_table_invoice_lines(table_id)
                        inv_latest = inv_svc.get_by_id(inv_row.id)
                        if getattr(inv_latest, "status", "") == "Draft":
                            inv_latest = inv_svc.confirm(inv_latest.id)
                        if getattr(inv_latest, "status", "") == "Confirmed":
                            inv_latest = inv_svc.mark_paid(inv_latest.id)
                        data["tickets"] = [t for t in data["tickets"] if t.get("table_id") != table_id]
                        data.setdefault("invoice_by_table", {}).pop(table_id, None)
                        _set_table_status(table_id, "cleaning")
                        for x in data.get("settlement_tickets", []):
                            if str(x.get("id") or "") == str(ticket_obj.get("id") or ""):
                                x["status"] = "approved"
                                x["handoff_stage"] = "approved_by_cashier"
                                x["approved_at"] = datetime.now().isoformat()
                                x["approved_by"] = current_user_id
                                x["invoice_number"] = getattr(inv_latest, "invoice_number", "")
                                x["invoice_status"] = getattr(inv_latest, "status", "")
                                break
                        _save_store(org_id, data)
                        ok_t.value = (
                            f"Payment approved for {ticket_obj.get('table_name', 'Table')}: "
                            f"{getattr(inv_latest, 'invoice_number', '')} marked {getattr(inv_latest, 'status', 'Paid')}. "
                            f"Sales posted: {posted_count}"
                            + (f", skipped: {skipped_count} (missing inventory link)." if skipped_count else "")
                            + "."
                        )
                        err_t.value = ""
                        refresh_tables()
                        refresh_form_options()
                        refresh_tickets()
                        refresh_client_orders()
                        refresh_ready_board()
                        refresh_settlement_tickets()
                        refresh_settlement_history()
                        refresh_metrics()
                        page.update()
                    except Exception as e:
                        err_t.value = str(e)
                        ok_t.value = ""
                        page.update()
                return fn

            settlement_tickets_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(
                                        f'{st.get("id","ST")} • {st.get("table_name","Table")}',
                                        color=P("text"),
                                        size=12,
                                    ),
                                    ft.Text(details or "No line details.", color=P("muted"), size=10),
                                    ft.Container(
                                        content=ft.Text(
                                            "Sent by Waiter",
                                            color=P("white"),
                                            size=9,
                                            weight=ft.FontWeight.BOLD,
                                        ),
                                        bgcolor=BLUE,
                                        border_radius=10,
                                        padding=ft.Padding.symmetric(horizontal=7, vertical=3),
                                    ),
                                ],
                                spacing=2,
                                expand=4,
                            ),
                            ft.Text(f'{_to_float(st.get("total"), 0.0):,.2f}', color=PRIMARY, size=12, expand=2),
                            ft.Text(str(st.get("payment_method") or "cash").title(), color=P("muted"), size=11, expand=2),
                            ft.Container(
                                content=(
                                    ft.Button(
                                        "Approve Paid Order",
                                        icon=ft.Icons.VERIFIED_OUTLINED,
                                        on_click=_approve_settlement(st),
                                        style=ft.ButtonStyle(
                                            bgcolor=GREEN,
                                            color=P("white"),
                                            shape=ft.RoundedRectangleBorder(radius=8),
                                        ),
                                    )
                                    if can("settlement")
                                    else ft.OutlinedButton(
                                        "Pending Cashier Approval",
                                        icon=ft.Icons.SCHEDULE_OUTLINED,
                                        disabled=True,
                                    )
                                ),
                                expand=3,
                            ),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                )
            )

    def refresh_settlement_history():
        settlement_history_col.controls.clear()
        rows = [x for x in data.get("settlement_tickets", []) if str(x.get("status") or "") == "approved"]
        rows = rows[-20:][::-1]
        if not rows:
            settlement_history_col.controls.append(ft.Text("No approved payment tickets yet.", color=P("muted"), size=12))
            return
        settlement_history_col.controls.append(
            table_header(
                [
                    ft.Text("Approved Ticket", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=4),
                    ft.Text("Invoice", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=3),
                    ft.Text("Amount", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Approved At", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=3),
                ]
            )
        )
        for st in rows:
            approved_at = str(st.get("approved_at") or st.get("created_at") or "")
            settlement_history_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(
                                        f'{st.get("id","ST")} • {st.get("table_name","Table")}',
                                        color=P("text"),
                                        size=12,
                                    ),
                                    ft.Text(
                                        f'By user ID: {st.get("approved_by") or st.get("created_by") or "-"}',
                                        color=P("muted"),
                                        size=10,
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "Approved by Cashier",
                                            color=P("white"),
                                            size=9,
                                            weight=ft.FontWeight.BOLD,
                                        ),
                                        bgcolor=GREEN,
                                        border_radius=10,
                                        padding=ft.Padding.symmetric(horizontal=7, vertical=3),
                                    ),
                                ],
                                spacing=2,
                                expand=4,
                            ),
                            ft.Text(
                                f'{st.get("invoice_number") or "-"} ({st.get("invoice_status") or "Paid"})',
                                color=P("muted"),
                                size=11,
                                expand=3,
                            ),
                            ft.Text(f'{_to_float(st.get("total"), 0.0):,.2f}', color=PRIMARY, size=12, expand=2),
                            ft.Text(approved_at.replace("T", " ")[:19] if approved_at else "-", color=P("muted"), size=11, expand=3),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                )
            )

    def _ensure_draft_invoice_for_table(table_id: str) -> object:
        inv_map = data.setdefault("invoice_by_table", {})
        iid = inv_map.get(table_id)
        if iid:
            try:
                existing = inv_svc.get_by_id(int(iid))
                if getattr(existing, "status", "") == "Draft":
                    return existing
            except Exception:
                pass
        inv_row = inv_svc.create_invoice(
            customer_name=f"Walk-in ({_table_name(table_id)})",
            customer_email="",
            customer_address="Restaurant floor",
            vat_percent=16.0,
            notes=f"Restaurant POS tab for {_table_name(table_id)}",
            created_by=current_user_id,
        )
        inv_map[table_id] = inv_row.id
        _save_store(org_id, data)
        return inv_row

    def _reconcile_invoice_sync() -> None:
        """
        Keep POS and Invoices module synchronized in both directions.
        """
        changed = False
        inv_map = data.setdefault("invoice_by_table", {})

        for table_id, iid in list(inv_map.items()):
            inv_obj = None
            try:
                inv_obj = inv_svc.get_by_id(int(iid))
            except Exception:
                inv_map.pop(table_id, None)
                for tk in data["tickets"]:
                    if str(tk.get("table_id") or "") == str(table_id) and int(tk.get("invoice_id") or 0) == int(iid):
                        tk["invoiced"] = False
                        tk["invoice_id"] = None
                changed = True
                continue

            status = str(getattr(inv_obj, "status", "") or "")
            if status in ("Paid", "Cancelled"):
                before = len(data["tickets"])
                data["tickets"] = [
                    t for t in data["tickets"]
                    if str(t.get("table_id") or "") != str(table_id)
                ]
                if len(data["tickets"]) != before:
                    changed = True
                inv_map.pop(table_id, None)
                for tb in data["tables"]:
                    if str(tb.get("id") or "") == str(table_id):
                        tb["status"] = "cleaning"
                        tb["updated_at"] = datetime.now().isoformat()
                        changed = True
                        break
            else:
                for tk in data["tickets"]:
                    if str(tk.get("table_id") or "") == str(table_id) and tk.get("status") in ("ready", "served"):
                        if int(tk.get("invoice_id") or 0) != int(iid):
                            tk["invoice_id"] = int(iid)
                            changed = True
                        if not tk.get("invoiced"):
                            tk["invoiced"] = True
                            changed = True

        for tk in data["tickets"]:
            iid = tk.get("invoice_id")
            if not iid:
                continue
            try:
                inv_obj = inv_svc.get_by_id(int(iid))
                if str(getattr(inv_obj, "status", "") or "") == "Cancelled" and tk.get("invoiced"):
                    tk["invoiced"] = False
                    changed = True
            except Exception:
                if tk.get("invoiced") or tk.get("invoice_id"):
                    tk["invoiced"] = False
                    tk["invoice_id"] = None
                    changed = True

        if changed:
            _save_store(org_id, data)
            sync_status_t.value = f"Invoice sync: updated at {datetime.now().strftime('%H:%M:%S')}"
            sync_status_t.color = GREEN
        else:
            sync_status_t.value = f"Invoice sync: up to date ({datetime.now().strftime('%H:%M:%S')})"
            sync_status_t.color = P("muted")

    def _active_menu_product_ids() -> set[int]:
        day = data.get("day_menu", {})
        if day.get("date") != _today_str():
            return set()
        out = set()
        for pid in day.get("product_ids", []):
            try:
                out.add(int(pid))
            except Exception:
                pass
        if not out and day.get("product_ids"):
            # Backward-compat: old key before Served Items split.
            for pid in day.get("product_ids", []):
                try:
                    out.add(int(pid))
                except Exception:
                    pass
        return out

    def refresh_form_options():
        table_dd.options = [
            ft.DropdownOption(
                key=str(t.get("id") or ""),
                text=f'{str(t.get("name") or "Table")} ({t.get("zone") or "Main"})',
            )
            for t in data["tables"]
            if str(t.get("id") or "").strip()
        ]
        order_table_dd.options = list(table_dd.options)
        settlement_table_dd.options = list(table_dd.options)
        if table_dd.options and not table_dd.value:
            table_dd.value = table_dd.options[0].key
        if order_table_dd.options and not order_table_dd.value:
            order_table_dd.value = order_table_dd.options[0].key
        if settlement_table_dd.options and not settlement_table_dd.value:
            settlement_table_dd.value = settlement_table_dd.options[0].key
        map_table_dd.options = list(table_dd.options)
        if map_table_dd.options and not map_table_dd.value:
            map_table_dd.value = map_table_dd.options[0].key
        products = _served_items(active_only=True)
        product_dd.options = [
            ft.DropdownOption(
                key=str(_to_int(p.get("id"), 0)),
                text=f'{str(p.get("name") or "Item")}  •  {_to_float(p.get("price", 0), 0.0):,.2f}',
            )
            for p in products
            if _to_int(p.get("id"), 0) > 0
        ]
        menu_pick_dd.options = [
            ft.DropdownOption(
                key=str(_to_int(p.get("id"), 0)),
                text=f'{str(p.get("name") or "Item")}  •  {_to_float(p.get("price", 0), 0.0):,.2f}',
            )
            for p in products
            if _to_int(p.get("id"), 0) > 0
        ]
        menu_ids = _active_menu_product_ids()
        menu_products = [p for p in products if _to_int(p.get("id"), 0) in menu_ids]
        order_product_dd.options = [
            ft.DropdownOption(
                key=str(_to_int(p.get("id"), 0)),
                text=f'{str(p.get("name") or "Item")}  •  {_to_float(p.get("price", 0), 0.0):,.2f}',
            )
            for p in menu_products
            if _to_int(p.get("id"), 0) > 0
        ]
        if product_dd.options and not product_dd.value:
            product_dd.value = product_dd.options[0].key
        if menu_pick_dd.options and not menu_pick_dd.value:
            menu_pick_dd.value = menu_pick_dd.options[0].key
        if order_product_dd.options and not order_product_dd.value:
            order_product_dd.value = order_product_dd.options[0].key
        if not order_product_dd.options:
            order_product_dd.value = None
        inventory_options = [ft.DropdownOption(key="", text="Not linked")]
        try:
            inventory_options.extend(
                [
                    ft.DropdownOption(
                        key=str(_to_int(getattr(p, "id", 0), 0)),
                        text=f'{str(getattr(p, "name", "") or "Item")}  •  {_to_float(getattr(p, "price", 0), 0.0):,.2f}',
                    )
                    for p in inv.get_all()
                    if _to_int(getattr(p, "id", 0), 0) > 0
                ]
            )
        except Exception:
            pass
        served_inventory_dd.options = inventory_options
        if served_inventory_dd.value is None:
            served_inventory_dd.value = ""

    def refresh_menu():
        menu_col.controls.clear()
        menu_ids = _active_menu_product_ids()
        products = _served_items(active_only=True)
        todays = [p for p in products if _to_int(p.get("id"), 0) in menu_ids]
        menu_col.controls.append(
            ft.Text(
                f"Today's menu date: {_today_str()}",
                color=P("muted"),
                size=11,
            )
        )
        if not todays:
            menu_col.controls.append(
                ft.Text("No menu items set for today.", color=P("muted"), size=12)
            )
            return
        menu_col.controls.append(
            table_header(
                [
                    ft.Text("Item", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=4),
                    ft.Text("Price", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=1),
                ]
            )
        )
        for p in todays:
            def _rm(pid: int):
                def fn(_):
                    menu = data.setdefault("day_menu", {"date": _today_str(), "product_ids": []})
                    if menu.get("date") != _today_str():
                        menu["date"] = _today_str()
                        menu["product_ids"] = []
                    menu["product_ids"] = [x for x in menu.get("product_ids", []) if int(x) != int(pid)]
                    _save_store(org_id, data)
                    refresh_form_options()
                    refresh_menu()
                    page.update()
                return fn

            menu_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(p.get("name", ""), color=P("text"), size=12, expand=4),
                            ft.Text(f'{float(p.get("price", 0)):,.2f}', color=P("muted"), size=12, expand=2),
                            ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=RED, on_click=_rm(int(p["id"])), expand=1),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                )
            )

    def refresh_served_items():
        served_items_col.controls.clear()
        rows = _served_items()
        if not rows:
            served_items_col.controls.append(ft.Text("No served items yet.", color=P("muted"), size=12))
            return
        served_items_col.controls.append(
            table_header(
                [
                    ft.Text("Photo", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=1),
                    ft.Text("Served Item", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=4),
                    ft.Text("Price", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Station", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Status", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Actions", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                ]
            )
        )
        for s in rows:
            def _toggle(item_id: int):
                def fn(_):
                    for x in data.get("served_items", []):
                        if int(x.get("id", 0)) == int(item_id):
                            x["active"] = not x.get("active", True)
                            break
                    _save_store(org_id, data)
                    refresh_form_options()
                    refresh_served_items()
                    refresh_menu()
                    page.update()
                return fn

            def _delete_item(item_id: int):
                def fn(_):
                    item_obj = next(
                        (x for x in data.get("served_items", []) if int(x.get("id", 0)) == int(item_id)),
                        None,
                    )
                    if not item_obj:
                        err_t.value = "Served item not found."
                        ok_t.value = ""
                        page.update()
                        return

                    def _confirm_delete(_):
                        data["served_items"] = [
                            x for x in data.get("served_items", [])
                            if int(x.get("id", 0)) != int(item_id)
                        ]
                        day_menu = data.setdefault("day_menu", {"date": _today_str(), "product_ids": []})
                        day_menu["product_ids"] = [
                            pid for pid in day_menu.get("product_ids", [])
                            if int(pid) != int(item_id)
                        ]
                        _save_store(org_id, data)
                        dlg.open = False
                        ok_t.value = "Served item deleted."
                        err_t.value = ""
                        refresh_form_options()
                        refresh_served_items()
                        refresh_menu()
                        page.update()

                    dlg = ft.AlertDialog(
                        modal=True,
                        title=ft.Text("Delete Served Item?"),
                        content=ft.Column(
                            [
                                ft.Text(
                                    f'Remove "{item_obj.get("name", "item")}" from served items?',
                                    color=P("text"),
                                    size=12,
                                ),
                                ft.Text(
                                    "It will also be removed from today's menu.",
                                    color=P("muted"),
                                    size=11,
                                ),
                            ],
                            tight=True,
                            spacing=6,
                        ),
                        actions=[
                            ft.TextButton("Cancel", on_click=lambda _: (setattr(dlg, "open", False), page.update())),
                            ft.Button(
                                "Delete",
                                on_click=_confirm_delete,
                                style=ft.ButtonStyle(bgcolor=RED, color=P("white")),
                            ),
                        ],
                        actions_alignment=ft.MainAxisAlignment.END,
                    )
                    page.show_dialog(dlg)
                return fn

            def _edit_item(item_obj: dict):
                def fn(_):
                    e_name = field("Served Item Name", value=item_obj.get("name", ""), expand=True)
                    e_price = field(
                        "Menu Price",
                        value=str(item_obj.get("price", "")),
                        keyboard=ft.KeyboardType.NUMBER,
                        expand=False,
                        width=140,
                    )
                    e_station = themed_dropdown(
                        label="Default Station",
                        options=[
                            ft.DropdownOption("assembly"),
                            ft.DropdownOption("grill"),
                            ft.DropdownOption("fryer"),
                            ft.DropdownOption("drinks"),
                            ft.DropdownOption("dessert"),
                        ],
                        value=item_obj.get("station", "assembly"),
                        expand=False,
                        width=150,
                    )
                    e_image = field(
                        "Food Image URL",
                        value=item_obj.get("image_url", ""),
                        expand=True,
                    )
                    e_inventory = themed_dropdown(
                        label="Inventory Link",
                        options=[],
                        value=str(_to_int(item_obj.get("inventory_product_id"), 0)) if _to_int(item_obj.get("inventory_product_id"), 0) > 0 else "",
                        expand=False,
                        width=240,
                    )
                    e_inventory.options = [ft.DropdownOption(key="", text="Not linked")]
                    try:
                        e_inventory.options.extend(
                            [
                                ft.DropdownOption(
                                    key=str(_to_int(getattr(p, "id", 0), 0)),
                                    text=f'{str(getattr(p, "name", "") or "Item")}  •  {_to_float(getattr(p, "price", 0), 0.0):,.2f}',
                                )
                                for p in inv.get_all()
                                if _to_int(getattr(p, "id", 0), 0) > 0
                            ]
                        )
                    except Exception:
                        pass
                    e_feedback = ft.Text("", color=P("muted"), size=11)
                    edit_image_session = {"session_id": None, "token": None}

                    async def _pick_edit_photo_direct():
                        try:
                            session = create_upload_session(
                                organization_id=org_id,
                                user_id=current_user_id,
                                file_name="food-photo",
                                size_bytes=IMAGE_MAX_BYTES,
                                category="image",
                            )
                            edit_image_session["session_id"] = session["id"]
                            edit_image_session["token"] = session["token"]
                            e_feedback.value = "Direct upload opened — upload in popup, then click Use Uploaded Photo."
                            e_feedback.color = AMBER
                            await open_direct_upload_bridge(page, session)
                        except Exception as ex:
                            e_feedback.value = str(ex)
                            e_feedback.color = RED
                        page.update()

                    async def _apply_edit_direct():
                        sid = edit_image_session.get("session_id")
                        tok = edit_image_session.get("token")
                        if not sid or not tok:
                            e_feedback.value = "Use Direct to Storage first."
                            e_feedback.color = RED
                            page.update()
                            return
                        try:
                            stored = _store_food_image_from_session(sid, tok)
                            edit_image_session["session_id"] = None
                            edit_image_session["token"] = None
                            e_image.value = stored
                            e_feedback.value = "Photo applied."
                            e_feedback.color = GREEN
                        except Exception as ex:
                            e_feedback.value = str(ex)
                            e_feedback.color = RED
                        page.update()

                    async def _pick_edit_photo():
                        use_data = pick_needs_file_bytes(page)
                        files = await ft.FilePicker().pick_files(
                            allow_multiple=False,
                            file_type=ft.FilePickerFileType.CUSTOM,
                            allowed_extensions=["png", "jpg", "jpeg", "webp", "gif"],
                            with_data=use_data,
                        )
                        if not files:
                            return
                        sel = files[0]
                        try:
                            if use_data:
                                if not sel.bytes:
                                    e_feedback.value = "Could not read image."
                                    e_feedback.color = RED
                                    page.update()
                                    return
                                stored = _store_food_image_bytes(
                                    sel.bytes, sel.name, e_name.value or sel.name
                                )
                            else:
                                if not sel.path or not os.path.isfile(sel.path):
                                    return
                                stored = _store_food_image(sel.path, e_name.value or sel.name)
                            e_image.value = stored
                            e_feedback.value = f"Selected: {sel.name}"
                            e_feedback.color = GREEN
                            page.update()
                        except Exception as ex:
                            e_feedback.value = str(ex)
                            e_feedback.color = RED
                            page.update()

                    def _save_edit(_):
                        nm = (e_name.value or "").strip()
                        if not nm:
                            e_feedback.value = "Name required."
                            e_feedback.color = RED
                            page.update()
                            return
                        try:
                            price = float(e_price.value or 0)
                        except ValueError:
                            e_feedback.value = "Price must be numeric."
                            e_feedback.color = RED
                            page.update()
                            return
                        if price <= 0:
                            e_feedback.value = "Price must be greater than zero."
                            e_feedback.color = RED
                            page.update()
                            return
                        inv_link_id = _to_int(e_inventory.value, 0)
                        if inv_link_id <= 0:
                            e_feedback.value = "Inventory link is required for sales posting."
                            e_feedback.color = RED
                            page.update()
                            return
                        for x in data.get("served_items", []):
                            if int(x.get("id", 0)) == int(item_obj.get("id", 0)):
                                x["name"] = nm
                                x["price"] = round(price, 2)
                                x["station"] = e_station.value or "assembly"
                                x["image_url"] = (e_image.value or "").strip()
                                x["inventory_product_id"] = inv_link_id
                                break
                        _save_store(org_id, data)
                        dlg.open = False
                        ok_t.value = "Served item updated."
                        err_t.value = ""
                        refresh_form_options()
                        refresh_served_items()
                        refresh_menu()
                        page.update()

                    dlg = ft.AlertDialog(
                        modal=True,
                        title=ft.Text("Edit Served Item"),
                        content=ft.Column(
                            [
                                ft.Row([_food_image(item_obj.get("image_url"), 60, 60)], spacing=8),
                                e_name,
                                ft.Row([e_price, e_station], spacing=10),
                                ft.Row([e_inventory], spacing=10),
                                ft.Row(
                                    [
                                        e_image,
                                        ft.Button(
                                            "Replace Photo",
                                            icon=ft.Icons.UPLOAD_FILE_OUTLINED,
                                            on_click=lambda _: page.run_task(_pick_edit_photo),
                                            style=ft.ButtonStyle(
                                                bgcolor=PRIMARY,
                                                color=P("white"),
                                                shape=ft.RoundedRectangleBorder(radius=8),
                                            ),
                                        ),
                                        ft.Button(
                                            "Direct to Storage",
                                            icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                                            visible=direct_upload_enabled(page),
                                            on_click=lambda _: page.run_task(_pick_edit_photo_direct),
                                            style=ft.ButtonStyle(
                                                bgcolor=P("accent"),
                                                color=PRIMARY,
                                                shape=ft.RoundedRectangleBorder(radius=8),
                                            ),
                                        ),
                                        ft.Button(
                                            "Use Uploaded Photo",
                                            icon=ft.Icons.CHECK_CIRCLE_OUTLINED,
                                            visible=direct_upload_enabled(page),
                                            on_click=lambda _: page.run_task(_apply_edit_direct),
                                            style=ft.ButtonStyle(
                                                bgcolor=P("accent"),
                                                color=GREEN,
                                                shape=ft.RoundedRectangleBorder(radius=8),
                                            ),
                                        ),
                                    ],
                                    spacing=10,
                                ),
                                e_feedback,
                            ],
                            tight=True,
                            spacing=8,
                        ),
                        actions=[
                            ft.TextButton("Cancel", on_click=lambda _: (setattr(dlg, "open", False), page.update())),
                            ft.Button(
                                "Save",
                                on_click=_save_edit,
                                style=ft.ButtonStyle(bgcolor=GREEN, color=P("white")),
                            ),
                        ],
                        actions_alignment=ft.MainAxisAlignment.END,
                    )
                    page.show_dialog(dlg)
                return fn

            served_items_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            _food_image(s.get("image_url"), 46, 46),
                            ft.Text(s.get("name", ""), color=P("text"), size=12, expand=4),
                            ft.Text(f'{float(s.get("price", 0)):,.2f}', color=P("muted"), size=12, expand=2),
                            ft.Text(s.get("station", "assembly"), color=P("muted"), size=11, expand=2),
                            ft.Text("active" if s.get("active", True) else "inactive", color=P("muted"), size=11, expand=2),
                            ft.Row(
                                [
                                    *(
                                        [
                                            ft.OutlinedButton(
                                                "Disable" if s.get("active", True) else "Enable",
                                                height=34,
                                                on_click=_toggle(int(s.get("id", 0))),
                                            ),
                                            ft.OutlinedButton(
                                                "Edit",
                                                height=34,
                                                on_click=_edit_item(s),
                                            ),
                                            ft.TextButton(
                                                "Delete",
                                                on_click=_delete_item(int(s.get("id", 0))),
                                                style=ft.ButtonStyle(color=RED),
                                            ),
                                        ]
                                        if can("catalog_manage")
                                        else [
                                            ft.Text("Read-only", color=P("muted"), size=11),
                                        ]
                                    ),
                                ],
                                expand=2,
                            ),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                )
            )

    def _set_table_status(table_id: str, new_status: str):
        for t in data["tables"]:
            if t["id"] == table_id:
                t["status"] = new_status
                t["updated_at"] = datetime.now().isoformat()
                break
        _save_store(org_id, data)

    def refresh_tables():
        tables_col.controls.clear()
        if not data["tables"]:
            tables_col.controls.append(ft.Text("No QR tables yet.", color=P("muted"), size=12))
            return
        updated_links = False
        tables_col.controls.append(
            table_header(
                [
                    ft.Text("Table", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Seats", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=1),
                    ft.Text("Zone", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Map", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=1),
                    ft.Text("Status", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Actions", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=4),
                ]
            )
        )

        for t in data["tables"]:
            expected_url = _order_url(_slug(t.get("name", "")))
            if str(t.get("order_url") or "") != expected_url:
                t["order_url"] = expected_url
                t["qr_url"] = _qr_url(expected_url)
                updated_links = True

            def _copy(url: str):
                def fn(_):
                    async def _do_copy():
                        try:
                            await ft.Clipboard().set(url)
                            ok_t.value = "Order link copied."
                            err_t.value = ""
                        except Exception:
                            err_t.value = "Clipboard copy failed on this device."
                            ok_t.value = ""
                        page.update()
                    page.run_task(_do_copy)
                return fn

            def _open_qr(url: str):
                def fn(_):
                    async def _do_open():
                        try:
                            await page.launch_url(url)
                        except Exception:
                            err_t.value = "Unable to open QR link on this device."
                            ok_t.value = ""
                            page.update()
                    page.run_task(_do_open)
                return fn

            def _delete(table_id: str):
                def fn(_):
                    data["tables"] = [x for x in data["tables"] if x["id"] != table_id]
                    _save_store(org_id, data)
                    refresh_tables()
                    refresh_form_options()
                    refresh_metrics()
                    page.update()
                return fn

            def _status(table_id: str, status: str):
                def fn(_):
                    _set_table_status(table_id, status)
                    refresh_tables()
                    page.update()
                return fn

            updated_at = t.get("updated_at")
            mins = None
            if updated_at:
                try:
                    dt = datetime.fromisoformat(updated_at)
                    mins = int((datetime.now() - dt).total_seconds() // 60)
                except Exception:
                    mins = None
            status = t.get("status", "open")

            tables_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(t["name"], color=P("text"), size=13, expand=2),
                            ft.Text(str(t["seats"]), color=P("muted"), size=12, expand=1),
                            ft.Text(t.get("zone") or "—", color=P("muted"), size=12, expand=2),
                            ft.Text(
                                f'{int(t.get("map_x", 50))}%, {int(t.get("map_y", 50))}%',
                                color=P("muted"),
                                size=11,
                                expand=1,
                            ),
                            ft.Container(
                                content=status_badge(
                                    f"{status}" + (f" • {mins}m" if mins is not None else ""),
                                    color=_table_status_color(status),
                                ),
                                expand=2,
                            ),
                            ft.Row(
                                [
                                    ft.OutlinedButton("Copy Link", height=36, on_click=_copy(t["order_url"])),
                                    ft.OutlinedButton("Open QR", height=36, on_click=_open_qr(t["qr_url"])),
                                    ft.IconButton(ft.Icons.DOOR_FRONT_DOOR_OUTLINED, tooltip="Set Open", on_click=_status(t["id"], "open")),
                                    ft.IconButton(ft.Icons.EVENT_SEAT_OUTLINED, tooltip="Set Occupied", on_click=_status(t["id"], "occupied")),
                                    ft.IconButton(ft.Icons.CLEANING_SERVICES_OUTLINED, tooltip="Set Cleaning", on_click=_status(t["id"], "cleaning")),
                                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=RED, on_click=_delete(t["id"])),
                                ],
                                spacing=6,
                                expand=4,
                            ),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                )
            )
        if updated_links:
            _save_store(org_id, data)

    def refresh_floor_map():
        floor_map_col.controls.clear()
        filter_key = floor_filter_dd.value or "all"
        tables = [
            t for t in data["tables"]
            if filter_key == "all" or (t.get("section") or "main") == filter_key
        ]
        floor_map_col.controls.append(
            ft.Text("Live Floor Layout Mode", color=P("text"), size=13, weight=ft.FontWeight.W_600)
        )
        if not tables:
            floor_map_col.controls.append(ft.Text("No tables in selected section.", color=P("muted"), size=12))
            return

        map_w = 680
        map_h = 340
        markers = []
        for t in tables:
            x = max(0, min(100, int(t.get("map_x", 50))))
            y = max(0, min(100, int(t.get("map_y", 50))))
            left = int((x / 100) * (map_w - 112))
            top = int((y / 100) * (map_h - 56))
            status = t.get("status", "open")
            markers.append(
                ft.Container(
                    left=left,
                    top=top,
                    width=112,
                    height=56,
                    bgcolor=P("card"),
                    border=ft.Border.all(2, _table_status_color(status)),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    content=ft.Column(
                        [
                            ft.Text(t.get("name", "Table"), color=P("text"), size=11, weight=ft.FontWeight.W_600),
                            ft.Text(f'{status} • {t.get("seats", 0)} seats', color=P("muted"), size=9),
                        ],
                        spacing=0,
                        tight=True,
                    ),
                )
            )
        floor_map_col.controls.append(
            ft.Container(
                width=map_w,
                height=map_h,
                bgcolor=P("accent"),
                border=ft.Border.all(1, P("border")),
                border_radius=12,
                padding=ft.Padding.all(8),
                content=ft.Stack(markers, width=map_w - 16, height=map_h - 16),
            )
        )

    def refresh_tickets():
        tickets_col.controls.clear()
        station_filter = station_filter_dd.value or "all"
        visible_tickets = [
            t for t in data["tickets"]
            if station_filter == "all" or (t.get("station") or "assembly") == station_filter
        ]
        if not visible_tickets:
            tickets_col.controls.append(ft.Text("No kitchen tickets.", color=P("muted"), size=12))
            return

        tickets_col.controls.append(
            table_header(
                [
                    ft.Text("Ticket", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=4),
                    ft.Text("SLA", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Status", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Actions", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                ]
            )
        )

        for tk in visible_tickets:
            def _set_status(ticket_id: str, status: str):
                def fn(_):
                    for x in data["tickets"]:
                        if x["id"] == ticket_id:
                            x["status"] = status
                            if status in ("in-prep", "ready"):
                                _sync_client_order_status(x.get("token"), status)
                            if status == "in-prep" and not x.get("prep_started_at"):
                                x["prep_started_at"] = datetime.now().isoformat()
                            if status == "ready":
                                x["ready_at"] = datetime.now().isoformat()
                    _save_store(org_id, data)
                    refresh_tickets()
                    refresh_ready_board()
                    refresh_metrics()
                    page.update()
                return fn

            def _delete(ticket_id: str):
                def fn(_):
                    data["tickets"] = [x for x in data["tickets"] if x["id"] != ticket_id]
                    _save_store(org_id, data)
                    refresh_tickets()
                    refresh_ready_board()
                    refresh_metrics()
                    page.update()
                return fn

            def _post_sale(ticket: dict):
                def fn(_):
                    try:
                        pid = _to_int(ticket.get("product_id"), 0)
                        qty = float(ticket.get("quantity") or 0)
                        if not pid or qty <= 0:
                            raise ValueError("Ticket is missing product/qty.")
                        inv_pid = _resolve_inventory_product_id(ticket)
                        if inv_pid:
                            sale_row = sales.create_sale(
                                inv_pid,
                                qty,
                                unit_price=float(ticket.get("unit_price") or 0) or None,
                                created_by=current_user_id,
                            )
                            ticket["sale_id"] = getattr(sale_row, "id", None)
                        if ticket.get("table_id"):
                            draft_inv = _ensure_draft_invoice_for_table(ticket["table_id"])
                            inv_svc.add_line(
                                draft_inv.id,
                                0,
                                ticket.get("product_name") or "Menu Item",
                                float(ticket.get("quantity") or 1),
                                float(ticket.get("unit_price") or 0),
                                f'POS {ticket.get("token", "KOT")} • {ticket.get("note", "")}',
                            )
                            ticket["invoice_id"] = draft_inv.id
                            ticket["invoiced"] = True
                        ticket["status"] = "served"
                        _sync_client_order_status(ticket.get("token"), "served")
                        if ticket.get("table_id"):
                            _set_table_status(ticket["table_id"], "occupied")
                        _save_store(org_id, data)
                        ok_t.value = (
                            "Served item posted and synced to invoice draft."
                            if inv_pid
                            else "Order completed and invoiced (not posted to Sales: link this served item to an Inventory product)."
                        )
                        err_t.value = ""
                        refresh_tickets()
                        refresh_ready_board()
                        refresh_metrics()
                        page.update()
                    except Exception as e:
                        err_t.value = str(e)
                        ok_t.value = ""
                        page.update()
                return fn

            def _close_ticket(ticket: dict, reason: str):
                def fn(_):
                    ticket["status"] = reason
                    _sync_client_order_status(ticket.get("token"), "cancelled" if reason in ("void", "comp") else reason)
                    ticket["close_reason"] = reason
                    ticket["closed_at"] = datetime.now().isoformat()
                    _save_store(org_id, data)
                    refresh_tickets()
                    refresh_ready_board()
                    refresh_metrics()
                    page.update()
                return fn

            elapsed = _mins_since(tk.get("prep_started_at"))
            sla = int(tk.get("sla_minutes") or 15)
            overdue = tk.get("status") == "in-prep" and elapsed is not None and elapsed > sla
            badge_color = RED if overdue else (AMBER if tk["status"] == "new" else BLUE if tk["status"] == "in-prep" else GREEN)
            tickets_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(f'{tk.get("token","KOT")}  •  {tk["title"]}', color=P("text"), size=12),
                                    ft.Row(
                                        [
                                            ft.Text(tk.get("channel", "dine-in"), color=P("muted"), size=10),
                                            ft.Container(
                                                content=ft.Text(
                                                    tk.get("station", "assembly"),
                                                    color=P("white"),
                                                    size=9,
                                                    weight=ft.FontWeight.BOLD,
                                                ),
                                                bgcolor=_station_color(tk.get("station", "assembly")),
                                                border_radius=12,
                                                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                            ),
                                        ],
                                        spacing=6,
                                    ),
                                ],
                                expand=4,
                                spacing=1,
                            ),
                            ft.Text(
                                f"{elapsed}m / {sla}m" if elapsed is not None else f"target {sla}m",
                                color=RED if overdue else P("muted"),
                                size=11,
                                expand=2,
                            ),
                            ft.Container(
                                content=status_badge(tk["status"], color=badge_color),
                                expand=2,
                            ),
                            ft.Row(
                                [
                                    ft.IconButton(ft.Icons.SCHEDULE_OUTLINED, tooltip="New", on_click=_set_status(tk["id"], "new")),
                                    ft.IconButton(ft.Icons.RESTAURANT_OUTLINED, tooltip="In Prep", on_click=_set_status(tk["id"], "in-prep")),
                                    ft.IconButton(ft.Icons.CHECK_CIRCLE_OUTLINE, tooltip="Ready", on_click=_set_status(tk["id"], "ready")),
                                    ft.IconButton(ft.Icons.POINT_OF_SALE_OUTLINED, tooltip="Post Sale", on_click=_post_sale(tk)),
                                    ft.IconButton(ft.Icons.MONEY_OFF_CSRED_OUTLINED, tooltip="Void", on_click=_close_ticket(tk, "void")),
                                    ft.IconButton(ft.Icons.VOLUNTEER_ACTIVISM_OUTLINED, tooltip="Comp", on_click=_close_ticket(tk, "comp")),
                                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=RED, tooltip="Delete", on_click=_delete(tk["id"])),
                                ],
                                spacing=0,
                                expand=2,
                            ),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                )
            )

    def refresh_ready_board():
        ready_board_col.controls.clear()
        ready = [t for t in data["tickets"] if t.get("status") == "ready"]
        served = [t for t in data["tickets"] if t.get("status") == "served"][:20]

        ready_board_col.controls.append(
            ft.Text("Customer Pickup Board (Token View)", color=P("text"), size=13, weight=ft.FontWeight.W_600)
        )

        if not ready and not served:
            ready_board_col.controls.append(ft.Text("No ready/served tokens.", color=P("muted"), size=12))
            return

        if ready:
            ready_board_col.controls.append(ft.Text("Ready Now", color=GREEN, size=12, weight=ft.FontWeight.W_600))
            ready_board_col.controls.append(
                ft.ResponsiveRow(
                    [
                        ft.Container(
                            col={"sm": 6, "md": 3},
                            content=ft.Container(
                                content=ft.Text(t.get("token", "KOT"), color=P("white"), size=14, weight=ft.FontWeight.BOLD),
                                bgcolor=GREEN,
                                border_radius=10,
                                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                                alignment=ft.Alignment(0, 0),
                            ),
                        )
                        for t in ready
                    ],
                    spacing=8,
                    run_spacing=8,
                )
            )

        if served:
            ready_board_col.controls.append(ft.Text("Recently Served", color=P("muted"), size=11))
            ready_board_col.controls.append(
                ft.ResponsiveRow(
                    [
                        ft.Container(
                            col={"sm": 6, "md": 3},
                            content=ft.Container(
                                content=ft.Text(t.get("token", "KOT"), color=P("text"), size=12),
                                bgcolor=P("accent"),
                                border=ft.Border.all(1, P("border")),
                                border_radius=10,
                                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                                alignment=ft.Alignment(0, 0),
                            ),
                        )
                        for t in served
                    ],
                    spacing=8,
                    run_spacing=8,
                )
            )

    def refresh_client_orders():
        orders_col.controls.clear()
        if not data["client_orders"]:
            orders_col.controls.append(
                ft.Text("No client QR orders yet.", color=P("muted"), size=12)
            )
            return
        orders_col.controls.append(
            table_header(
                [
                    ft.Text("Client Order", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=4),
                    ft.Text("Wait", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Status", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Next Step", color=P("muted"), size=11, weight=ft.FontWeight.W_600, expand=3),
                ]
            )
        )
        def _ticket_for_order(order_obj: dict) -> dict | None:
            tok = str(order_obj.get("token") or "")
            return next((t for t in data["tickets"] if str(t.get("token") or "") == tok), None)

        def _status_label(s: str) -> str:
            mapping = {
                "new": "Pending Waiter",
                "accepted": "Accepted",
                "in-prep": "In Preparation",
                "ready": "Ready",
                "served": "Served",
                "void": "Cancelled",
                "comp": "Cancelled",
                "cancelled": "Cancelled",
            }
            return mapping.get(s, s.title())

        def _go_sales_view(_):
            try:
                if on_navigate:
                    on_navigate("sales")
                    return
                # Keep behavior explicit; avoid route changes that can trigger
                # a full-screen fallback when not mapped by the router.
                return
            except Exception:
                pass

        for o in data["client_orders"]:
            ticket = _ticket_for_order(o)
            raw_status = str(ticket.get("status") if ticket else o.get("status", "new"))
            sc = AMBER if raw_status in ("new", "accepted") else BLUE if raw_status == "in-prep" else GREEN

            def _accept_and_send(order_obj: dict):
                def fn(_):
                    try:
                        now_iso = datetime.now().isoformat()
                        for x in data["client_orders"]:
                            if x["id"] == order_obj["id"]:
                                x["status"] = "accepted"
                                x["accepted_at"] = now_iso
                                x["forwarded_at"] = now_iso
                        tk = _ticket_for_order(order_obj)
                        if not tk:
                            data["tickets"].append(
                                {
                                    "id": f"tk-{int(datetime.now().timestamp() * 1000)}",
                                    "token": order_obj.get("token", _next_token("KOT", data["tickets"])),
                                    "title": order_obj["title"],
                                    "status": "in-prep",
                                    "table_id": order_obj.get("table_id"),
                                    "product_id": order_obj.get("product_id"),
                                    "product_name": order_obj.get("product_name"),
                                    "quantity": order_obj.get("quantity"),
                                    "unit_price": order_obj.get("unit_price"),
                                    "note": order_obj.get("note", ""),
                                    "source": "qr-client",
                                    "channel": order_obj.get("channel", "dine-in"),
                                    "sla_minutes": int(order_obj.get("sla_minutes") or 15),
                                    "station": "assembly",
                                    "prep_started_at": now_iso,
                                }
                            )
                        elif str(tk.get("status") or "") in ("new", "accepted"):
                            tk["status"] = "in-prep"
                            tk["prep_started_at"] = tk.get("prep_started_at") or now_iso
                        _sync_client_order_status(order_obj.get("token"), "in-prep")
                        if order_obj.get("table_id"):
                            _set_table_status(order_obj["table_id"], "occupied")
                        _save_store(org_id, data)
                        ok_t.value = "Order accepted and moved to In Preparation."
                        err_t.value = ""
                        refresh_client_orders()
                        refresh_tickets()
                        refresh_ready_board()
                        refresh_metrics()
                        page.update()
                    except Exception as e:
                        err_t.value = str(e)
                        ok_t.value = ""
                        page.update()
                return fn

            def _advance_status(order_obj: dict, next_status: str, ok_msg: str):
                def fn(_):
                    tk = _ticket_for_order(order_obj)
                    if not tk:
                        err_t.value = "Kitchen ticket not found for this order."
                        ok_t.value = ""
                        page.update()
                        return
                    tk["status"] = next_status
                    if next_status == "in-prep" and not tk.get("prep_started_at"):
                        tk["prep_started_at"] = datetime.now().isoformat()
                    if next_status == "ready":
                        tk["ready_at"] = datetime.now().isoformat()
                    _sync_client_order_status(tk.get("token"), next_status)
                    _save_store(org_id, data)
                    ok_t.value = ok_msg
                    err_t.value = ""
                    refresh_client_orders()
                    refresh_tickets()
                    refresh_ready_board()
                    refresh_metrics()
                    page.update()
                return fn

            def _complete_and_post_sale(order_obj: dict):
                def fn(_):
                    tk = _ticket_for_order(order_obj)
                    if not tk:
                        err_t.value = "Kitchen ticket not found for this order."
                        ok_t.value = ""
                        page.update()
                        return
                    try:
                        pid = _to_int(tk.get("product_id"), 0)
                        qty = float(tk.get("quantity") or 0)
                        if not pid or qty <= 0:
                            raise ValueError("Ticket is missing product/qty.")
                        inv_pid = _resolve_inventory_product_id(tk)
                        if inv_pid:
                            sale_row = sales.create_sale(
                                inv_pid,
                                qty,
                                unit_price=float(tk.get("unit_price") or 0) or None,
                                created_by=current_user_id,
                            )
                            tk["sale_id"] = getattr(sale_row, "id", None)
                        if tk.get("table_id"):
                            draft_inv = _ensure_draft_invoice_for_table(tk["table_id"])
                            inv_svc.add_line(
                                draft_inv.id,
                                0,
                                tk.get("product_name") or "Menu Item",
                                float(tk.get("quantity") or 1),
                                float(tk.get("unit_price") or 0),
                                f'POS {tk.get("token", "KOT")} • {tk.get("note", "")}',
                            )
                            tk["invoice_id"] = draft_inv.id
                            tk["invoiced"] = True
                        tk["status"] = "served"
                        _sync_client_order_status(tk.get("token"), "served")
                        if tk.get("table_id"):
                            _set_table_status(tk["table_id"], "occupied")
                        _save_store(org_id, data)
                        ok_t.value = (
                            "Order completed and posted to Sales + invoice draft."
                            if inv_pid
                            else "Order completed and invoiced (not posted to Sales: link this served item to an Inventory product)."
                        )
                        err_t.value = ""
                        refresh_client_orders()
                        refresh_tickets()
                        refresh_ready_board()
                        refresh_metrics()
                        page.update()
                    except Exception as e:
                        err_t.value = str(e)
                        ok_t.value = ""
                        page.update()
                return fn

            wait_mins = _mins_since(o.get("created_at"))
            next_action_btn: ft.Control
            if raw_status in ("new", "accepted"):
                next_action_btn = ft.Button(
                    "Accept & Send to Kitchen",
                    height=36,
                    icon=ft.Icons.FORWARD_TO_INBOX_OUTLINED,
                    on_click=_accept_and_send(o),
                    style=ft.ButtonStyle(
                        bgcolor=PRIMARY,
                        color=P("white"),
                        shape=ft.RoundedRectangleBorder(radius=8),
                    ),
                )
            elif raw_status == "in-prep":
                next_action_btn = ft.Button(
                    "Mark Ready",
                    height=36,
                    icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                    on_click=_advance_status(o, "ready", "Order marked ready."),
                    style=ft.ButtonStyle(
                        bgcolor=GREEN,
                        color=P("white"),
                        shape=ft.RoundedRectangleBorder(radius=8),
                    ),
                )
            elif raw_status == "ready":
                if can("settlement"):
                    next_action_btn = ft.Button(
                        "Collect Payment & Post Sale",
                        height=36,
                        icon=ft.Icons.POINT_OF_SALE_OUTLINED,
                        on_click=_complete_and_post_sale(o),
                        style=ft.ButtonStyle(
                            bgcolor=GREEN,
                            color=P("white"),
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                    )
                else:
                    def _send_to_cashier(order_obj: dict):
                        def fn(_):
                            tk = _ticket_for_order(order_obj)
                            if not tk:
                                err_t.value = "Kitchen ticket not found for this order."
                                ok_t.value = ""
                                page.update()
                                return
                            table_id = str(tk.get("table_id") or order_obj.get("table_id") or "")
                            if create_payment_ticket_for_table(table_id):
                                _sync_client_order_status(tk.get("token"), "ready")
                                _save_store(org_id, data)
                                refresh_client_orders()
                                refresh_settlement_tickets()
                                refresh_metrics()
                                page.update()
                        return fn
                    next_action_btn = ft.Button(
                        "Send Payment to Cashier",
                        height=36,
                        icon=ft.Icons.REQUEST_PAGE_OUTLINED,
                        on_click=_send_to_cashier(o),
                        style=ft.ButtonStyle(
                            bgcolor=BLUE,
                            color=P("white"),
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                    )
            else:
                if raw_status == "served":
                    next_action_btn = ft.OutlinedButton(
                        "View in Sales",
                        height=36,
                        icon=ft.Icons.ANALYTICS_OUTLINED,
                        on_click=_go_sales_view,
                    )
                else:
                    next_action_btn = ft.OutlinedButton(
                        "Completed",
                        height=36,
                        icon=ft.Icons.TASK_ALT_OUTLINED,
                        disabled=True,
                    )
            orders_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(f'{o.get("token","ORD")}  •  {o["title"]}', color=P("text"), size=12),
                                    ft.Text(o.get("channel", "dine-in"), color=P("muted"), size=10),
                                ],
                                expand=4,
                                spacing=1,
                            ),
                            ft.Text(f"{wait_mins}m" if wait_mins is not None else "—", color=P("muted"), size=11, expand=2),
                            ft.Container(
                                content=status_badge(_status_label(raw_status), color=sc),
                                expand=2,
                            ),
                            ft.Container(content=next_action_btn, expand=3),
                        ],
                        spacing=8,
                    ),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                )
            )

    def add_table(_):
        err_t.value = ""
        ok_t.value = ""
        name = (f_table.value or "").strip()
        if not name:
            err_t.value = "Table name required."
            page.update()
            return
        try:
            seats = int(f_seats.value or 0)
        except ValueError:
            err_t.value = "Seats must be a number."
            page.update()
            return
        table_id = f"tbl-{int(datetime.now().timestamp() * 1000)}"
        slug = _slug(name)
        url = _order_url(slug)
        data["tables"].append(
            {
                "id": table_id,
                "name": name,
                "seats": seats if seats > 0 else 0,
                "zone": (f_zone.value or "").strip(),
                "section": ((f_zone.value or "").strip().lower() or "main"),
                "map_x": 50,
                "map_y": 50,
                "status": "open",
                "updated_at": datetime.now().isoformat(),
                "order_url": url,
                "qr_url": _qr_url(url),
            }
        )
        _save_store(org_id, data)
        f_table.value = ""
        f_seats.value = ""
        f_zone.value = ""
        ok_t.value = "Table QR ordering point created."
        refresh_tables()
        refresh_form_options()
        refresh_metrics()
        refresh_floor_map()
        page.update()

    def add_menu_item(_):
        raw_pid = menu_pick_dd.value
        if raw_pid is None or str(raw_pid).strip() == "":
            err_t.value = "Select a served item to add to today's menu (add catalog items first if the list is empty)."
            page.update()
            return
        try:
            pid = int(str(raw_pid).strip())
        except (TypeError, ValueError):
            err_t.value = "Invalid menu selection — pick an item from the list."
            page.update()
            return
        if pid <= 0:
            err_t.value = "Invalid menu selection — pick an item from the list."
            page.update()
            return
        menu = data.setdefault("day_menu", {"date": _today_str(), "product_ids": []})
        if menu.get("date") != _today_str():
            menu["date"] = _today_str()
            menu["product_ids"] = []
        if pid not in [int(x) for x in menu.get("product_ids", [])]:
            menu["product_ids"].append(pid)
        _save_store(org_id, data)
        refresh_form_options()
        refresh_menu()
        ok_t.value = "Added to today's menu."
        err_t.value = ""
        page.update()

    def clear_menu(_):
        data["day_menu"] = {"date": _today_str(), "product_ids": []}
        _save_store(org_id, data)
        refresh_form_options()
        refresh_menu()
        ok_t.value = "Today's menu cleared."
        err_t.value = ""
        page.update()

    def place_client_qr_order(_):
        err_t.value = ""
        ok_t.value = ""
        if not order_table_dd.value:
            err_t.value = "Select table."
            page.update()
            return
        if not order_product_dd.value:
            err_t.value = "No item in today's menu selected."
            page.update()
            return
        try:
            qty = float(order_qty.value or 1)
        except ValueError:
            err_t.value = "Quantity must be numeric."
            page.update()
            return
        if qty <= 0:
            err_t.value = "Quantity must be greater than zero."
            page.update()
            return
        try:
            sla_minutes = int(prep_sla.value or 15)
        except ValueError:
            err_t.value = "Prep SLA must be a number."
            page.update()
            return
        if sla_minutes <= 0:
            err_t.value = "Prep SLA must be greater than zero."
            page.update()
            return
        try:
            prod = _served_by_id(int(order_product_dd.value))
        except Exception:
            prod = None
        if not prod:
            err_t.value = "Served item not found."
            page.update()
            return
        table_obj = next((t for t in data["tables"] if t["id"] == order_table_dd.value), None)
        table_name = table_obj["name"] if table_obj else "Table"
        note = (order_note.value or "").strip()
        title = f'{table_name}: {qty:g} x {prod.get("name","Item")}' + (f" — {note}" if note else "")
        data["client_orders"].append(
            {
                "id": f"ord-{int(datetime.now().timestamp() * 1000)}",
                "token": _next_token("ORD", data["client_orders"]),
                "title": title,
                "status": "new",
                "table_id": order_table_dd.value,
                "product_id": int(prod.get("id")),
                "product_name": prod.get("name", "Item"),
                "quantity": qty,
                "unit_price": float(prod.get("price") or 0),
                "note": note,
                "channel": order_channel_dd.value or "dine-in",
                "sla_minutes": sla_minutes,
                "source": "qr-client",
                "created_at": datetime.now().isoformat(),
            }
        )
        _set_table_status(order_table_dd.value, "occupied")
        _save_store(org_id, data)
        order_qty.value = "1"
        order_note.value = ""
        ok_t.value = "Client QR order placed. Waiter notified."
        refresh_client_orders()
        refresh_ready_board()
        refresh_metrics()
        page.update()

    def add_ticket(_):
        err_t.value = ""
        ok_t.value = ""
        if not product_dd.value:
            err_t.value = "Select menu item."
            page.update()
            return
        if not table_dd.value:
            err_t.value = "Create/select table first."
            page.update()
            return
        try:
            qty = float(f_ticket_qty.value or 1)
        except ValueError:
            err_t.value = "Quantity must be numeric."
            page.update()
            return
        if qty <= 0:
            err_t.value = "Quantity must be greater than zero."
            page.update()
            return
        try:
            sla_minutes = int(prep_sla.value or 15)
        except ValueError:
            err_t.value = "Prep SLA must be a number."
            page.update()
            return
        if sla_minutes <= 0:
            err_t.value = "Prep SLA must be greater than zero."
            page.update()
            return
        try:
            prod = _served_by_id(int(product_dd.value))
        except Exception:
            prod = None
        if not prod:
            err_t.value = "Served item not found."
            page.update()
            return
        table_obj = next((t for t in data["tables"] if t["id"] == table_dd.value), None)
        table_name = table_obj["name"] if table_obj else "Table"
        note = (f_ticket.value or "").strip()
        title = f'{table_name}: {qty:g} x {prod.get("name","Item")}' + (f" — {note}" if note else "")
        data["tickets"].append(
            {
                "id": f"tk-{int(datetime.now().timestamp() * 1000)}",
                "token": _next_token("KOT", data["tickets"]),
                "title": title,
                "status": status_dd.value or "new",
                "table_id": table_dd.value,
                "product_id": int(prod.get("id")),
                "product_name": prod.get("name", "Item"),
                "quantity": qty,
                "unit_price": float(prod.get("price") or 0),
                "note": note,
                "channel": "dine-in",
                "sla_minutes": sla_minutes,
                "station": station_dd.value or prod.get("station") or "assembly",
            }
        )
        _set_table_status(table_dd.value, "occupied")
        _save_store(org_id, data)
        f_ticket.value = ""
        f_ticket_qty.value = "1"
        status_dd.value = "new"
        ok_t.value = "Kitchen ticket added."
        refresh_tickets()
        refresh_ready_board()
        refresh_metrics()
        page.update()

    async def apply_served_direct_upload():
        session_id = served_image_session.get("session_id")
        token = served_image_session.get("token")
        if not session_id or not token:
            err_t.value = "Open Direct to Storage first and upload a photo."
            page.update()
            return
        try:
            stored = _store_food_image_from_session(session_id, token)
            served_image.value = stored
            served_image_session["session_id"] = None
            served_image_session["token"] = None
            served_file_t.value = "Photo ready from direct upload."
            served_file_t.color = GREEN
            ok_t.value = "Food image uploaded."
            err_t.value = ""
        except Exception as e:
            err_t.value = str(e)
            ok_t.value = ""
        page.update()

    def add_served_item(_):
        nm = (served_name.value or "").strip()
        if not nm:
            err_t.value = "Served item name required."
            ok_t.value = ""
            page.update()
            return
        try:
            price = float(served_price.value or 0)
        except ValueError:
            err_t.value = "Menu price must be numeric."
            ok_t.value = ""
            page.update()
            return
        if price <= 0:
            err_t.value = "Menu price must be greater than zero."
            ok_t.value = ""
            page.update()
            return
        inv_link_id = _to_int(served_inventory_dd.value, 0)
        # Inventory link is optional: catalog items can exist before stock SKUs exist.
        # Settlement / "post sale" skip inventory-backed sales until a link is set (see _resolve_inventory_product_id).
        img = (served_image.value or "").strip()
        if img and not (img.startswith("http://") or img.startswith("https://") or img.startswith("/")):
            err_t.value = "Food image must be a valid URL/path."
            ok_t.value = ""
            page.update()
            return
        sid = int(datetime.now().timestamp() * 1000)
        data.setdefault("served_items", []).append(
            {
                "id": sid,
                "name": nm,
                "price": round(price, 2),
                "station": served_station_dd.value or "assembly",
                "active": True,
                "inventory_product_id": inv_link_id,
                "image_url": img,
            }
        )
        _save_store(org_id, data)
        served_name.value = ""
        served_price.value = ""
        served_image.value = ""
        served_inventory_dd.value = ""
        ok_t.value = (
            "Served item added."
            if inv_link_id > 0
            else "Served item added (not linked to inventory — link a product later for automatic sales posting)."
        )
        err_t.value = ""
        refresh_form_options()
        refresh_served_items()
        refresh_menu()
        served_file_t.value = "No image selected."
        served_file_t.color = P("muted")
        page.update()


    async def pick_served_image_direct():
        err_t.value = ok_t.value = ""
        try:
            session = create_upload_session(
                organization_id=org_id,
                user_id=current_user_id,
                file_name="food-photo",
                size_bytes=IMAGE_MAX_BYTES,
                category="image",
            )
            served_image_session["session_id"] = session["id"]
            served_image_session["token"] = session["token"]
            served_file_t.value = (
                "Direct upload opened — choose your photo in the popup."
            )
            served_file_t.color = AMBER
            await open_direct_upload_bridge(page, session)
        except Exception as e:
            err_t.value = str(e)
        page.update()

    async def pick_served_image():
        use_data = pick_needs_file_bytes(page)
        files = await ft.FilePicker().pick_files(
            allow_multiple=False,
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["png", "jpg", "jpeg", "webp", "gif"],
            with_data=use_data,
        )
        if not files:
            return
        sel = files[0]
        try:
            if use_data:
                if not sel.bytes:
                    err_t.value = "Could not read image."
                    ok_t.value = ""
                    page.update()
                    return
                stored = _store_food_image_bytes(
                    sel.bytes, sel.name, served_name.value or sel.name
                )
            else:
                if not sel.path or not os.path.isfile(sel.path):
                    return
                stored = _store_food_image(sel.path, served_name.value or sel.name)
            served_image.value = stored
            served_file_t.value = f"Selected: {sel.name}"
            served_file_t.color = GREEN
            ok_t.value = "Food image uploaded."
            err_t.value = ""
            page.update()
        except Exception as e:
            err_t.value = str(e)
            ok_t.value = ""
            page.update()

    def create_invoice_for_table(_):
        err_t.value = ""
        ok_t.value = ""
        if not table_dd.value:
            err_t.value = "Select table."
            page.update()
            return
        table_obj = next((t for t in data["tables"] if t["id"] == table_dd.value), None)
        if not table_obj:
            err_t.value = "Selected table not found."
            page.update()
            return
        ready_tickets = [
            t for t in data["tickets"]
            if t.get("table_id") == table_dd.value and t.get("status") in ("ready", "served")
        ]
        if not ready_tickets:
            err_t.value = "No ready/served tickets for this table."
            page.update()
            return
        try:
            inv_row, added_lines = _sync_table_invoice_lines(table_dd.value)
            if added_lines:
                ok_t.value = f"Invoice draft synced ({added_lines} line(s)): {inv_row.invoice_number}"
            else:
                ok_t.value = f"Invoice draft already synced: {inv_row.invoice_number}"
            err_t.value = ""
            page.update()
        except Exception as e:
            err_t.value = str(e)
            ok_t.value = ""
            page.update()

    def _sync_table_invoice_lines(table_id: str) -> tuple[object, int]:
        table_tickets = [
            t for t in data["tickets"]
            if t.get("table_id") == table_id and t.get("status") in ("ready", "served")
        ]
        if not table_tickets:
            raise ValueError("No ready/served tickets for this table.")
        inv_row = _ensure_draft_invoice_for_table(table_id)
        added = 0
        for tk in table_tickets:
            if tk.get("invoiced"):
                continue
            inv_row = inv_svc.add_line(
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
        _save_store(org_id, data)
        return inv_row, added

    def close_table_tab(_):
        err_t.value = ""
        ok_t.value = ""
        if not table_dd.value:
            err_t.value = "Select table."
            page.update()
            return
        table_id = table_dd.value
        table_obj = next((t for t in data["tables"] if t["id"] == table_id), None)
        if not table_obj:
            err_t.value = "Selected table not found."
            page.update()
            return
        ready_served = [
            t for t in data["tickets"]
            if t.get("table_id") == table_id and t.get("status") in ("ready", "served")
        ]
        if not ready_served:
            err_t.value = "No ready/served tickets for this table."
            page.update()
            return
        try:
            draft_subtotal = 0.0
            draft_vat = 0.0
            inv_id = data.setdefault("invoice_by_table", {}).get(table_id)
            if inv_id:
                try:
                    inv_prev = inv_svc.get_by_id(int(inv_id))
                    if getattr(inv_prev, "status", "") == "Draft":
                        draft_subtotal = float(inv_prev.subtotal)
                        draft_vat = float(inv_prev.vat_amount)
                except Exception:
                    pass
            unsynced = [t for t in ready_served if not t.get("invoiced")]
            unsynced_subtotal = round(sum(_ticket_amount(t) for t in unsynced), 2)
            vat_percent = float(getattr(inv_prev, "vat_percent", 16.0)) if "inv_prev" in locals() else 16.0
            next_subtotal = round(draft_subtotal + unsynced_subtotal, 2)
            next_vat = round(next_subtotal * vat_percent / 100.0, 2)
            next_total = round(next_subtotal + next_vat, 2)

            def _do_close(_):
                try:
                    inv_row, _ = _sync_table_invoice_lines(table_id)
                    inv_latest = inv_svc.get_by_id(inv_row.id)
                    if getattr(inv_latest, "status", "") == "Draft":
                        inv_latest = inv_svc.confirm(inv_latest.id)
                    if getattr(inv_latest, "status", "") == "Confirmed":
                        inv_latest = inv_svc.mark_paid(inv_latest.id)
                    data["tickets"] = [t for t in data["tickets"] if t.get("table_id") != table_id]
                    data.setdefault("invoice_by_table", {}).pop(table_id, None)
                    _set_table_status(table_id, "cleaning")
                    _save_store(org_id, data)
                    dlg.open = False
                    ok_t.value = (
                        f"Table {table_obj.get('name', '')} closed via {settlement_method_dd.value or 'cash'}: "
                        f"{inv_latest.invoice_number} marked {inv_latest.status}."
                    )
                    err_t.value = ""
                    refresh_tables()
                    refresh_form_options()
                    refresh_tickets()
                    refresh_ready_board()
                    refresh_metrics()
                    page.update()
                except Exception as e:
                    dlg.open = False
                    err_t.value = str(e)
                    ok_t.value = ""
                    page.update()

            dlg = ft.AlertDialog(
                modal=True,
                title=ft.Text(f"Settle {table_obj.get('name', 'Table')}"),
                content=ft.Column(
                    [
                        ft.Text(f"Subtotal: {next_subtotal:,.2f}", color=P("text"), size=12),
                        ft.Text(f"VAT ({vat_percent:.0f}%): {next_vat:,.2f}", color=P("text"), size=12),
                        ft.Text(f"Total: {next_total:,.2f}", color=PRIMARY, size=13, weight=ft.FontWeight.BOLD),
                        ft.Text(f"Unsynced ticket lines: {len(unsynced)}", color=P("muted"), size=11),
                        settlement_method_dd,
                    ],
                    spacing=8,
                    tight=True,
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda _: (setattr(dlg, "open", False), page.update())),
                    ft.Button(
                        "Confirm & Close Table",
                        on_click=_do_close,
                        style=ft.ButtonStyle(bgcolor=GREEN, color=P("white")),
                    ),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            page.show_dialog(dlg)
        except Exception as e:
            err_t.value = str(e)
            ok_t.value = ""
            page.update()

    def create_payment_ticket(_):
        err_t.value = ""
        ok_t.value = ""
        table_id = settlement_table_dd.value or table_dd.value
        if not table_id:
            err_t.value = "Select settlement table."
            page.update()
            return
        existing_pending = next(
            (
                x
                for x in data.get("settlement_tickets", [])
                if str(x.get("table_id") or "") == str(table_id) and str(x.get("status") or "") == "pending"
            ),
            None,
        )
        if existing_pending:
            err_t.value = f"Pending payment ticket already exists for {_table_name(table_id)}."
            ok_t.value = ""
            page.update()
            return
        try:
            st = _compose_settlement_ticket(table_id, settlement_method_dd.value or "cash")
            data.setdefault("settlement_tickets", []).append(st)
            _save_store(org_id, data)
            ok_t.value = (
                f"Payment ticket created for {st.get('table_name', 'Table')}: "
                f"Subtotal {st.get('subtotal', 0):,.2f}, VAT {st.get('vat_amount', 0):,.2f}, Total {st.get('total', 0):,.2f}."
            )
            err_t.value = ""
            refresh_settlement_tickets()
            refresh_settlement_history()
            refresh_metrics()
            page.update()
        except Exception as e:
            err_t.value = str(e)
            ok_t.value = ""
            page.update()

    def create_payment_ticket_for_table(table_id: str) -> bool:
        if not table_id:
            err_t.value = "Select settlement table."
            ok_t.value = ""
            page.update()
            return False
        existing_pending = next(
            (
                x
                for x in data.get("settlement_tickets", [])
                if str(x.get("table_id") or "") == str(table_id) and str(x.get("status") or "") == "pending"
            ),
            None,
        )
        if existing_pending:
            err_t.value = f"Pending payment ticket already exists for {_table_name(table_id)}."
            ok_t.value = ""
            page.update()
            return False
        try:
            st = _compose_settlement_ticket(table_id, settlement_method_dd.value or "cash")
            data.setdefault("settlement_tickets", []).append(st)
            _save_store(org_id, data)
            ok_t.value = (
                f"Payment ticket sent to cashier for {st.get('table_name', 'Table')}: "
                f"Total {st.get('total', 0):,.2f}."
            )
            err_t.value = ""
            refresh_settlement_tickets()
            refresh_settlement_history()
            refresh_metrics()
            page.update()
            return True
        except Exception as e:
            err_t.value = str(e)
            ok_t.value = ""
            page.update()
            return False

    def clear_table_tickets(_):
        if not table_dd.value:
            return
        data["tickets"] = [t for t in data["tickets"] if t.get("table_id") != table_dd.value]
        _set_table_status(table_dd.value, "cleaning")
        _save_store(org_id, data)
        refresh_tickets()
        refresh_ready_board()
        refresh_metrics()
        page.update()

    async def _do_export_shift():
        rows = pending_export["rows"] or []
        pending_export["rows"] = None
        if not rows:
            return
        fn = f"shift_close_{org_id}_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        try:
            if save_file_needs_src_bytes(page):
                await ft.FilePicker().save_file(
                    dialog_title="Export Shift Close Report",
                    file_name=fn,
                    src_bytes=csv_rows_to_bytes(rows),
                )
                ok_t.value = "Shift report downloaded."
                err_t.value = ""
                page.update()
                return
            path = await ft.FilePicker().save_file(
                dialog_title="Export Shift Close Report",
                file_name=fn,
            )
            if not path:
                return
            if not path.lower().endswith(".csv"):
                path = f"{path}.csv"
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                for row in rows:
                    w.writerow(row)
            ok_t.value = f"Shift report exported: {path}"
            err_t.value = ""
            page.update()
        except Exception as e:
            err_t.value = f"Export failed: {e}"
            ok_t.value = ""
            page.update()

    def build_shift_rows():
        today = datetime.now().date()
        today_sales = [
            s for s in sales.get_all()
            if getattr(s, "created_at", None) and s.created_at.date() == today
        ]
        gross = round(sum(float(s.total_revenue) for s in today_sales), 2)
        total_orders = len(today_sales)
        avg_order = round(gross / total_orders, 2) if total_orders else 0.0
        try:
            opening = float(shift_opening.value or 0)
            paid_out = float(shift_paid_out.value or 0)
            actual = float(shift_actual.value or 0)
        except ValueError:
            raise ValueError("Shift cash fields must be valid numbers.")
        expected_cash = round(opening + gross - paid_out, 2)
        variance = round(actual - expected_cash, 2)
        open_tables = len([t for t in data["tables"] if t.get("status", "open") != "open"])
        open_tickets = len([t for t in data["tickets"] if t.get("status") not in ("ready", "served", "void", "comp")])
        void_tickets = [t for t in data["tickets"] if t.get("status") == "void" or t.get("close_reason") == "void"]
        comp_tickets = [t for t in data["tickets"] if t.get("status") == "comp" or t.get("close_reason") == "comp"]
        void_amount = round(sum(_ticket_amount(t) for t in void_tickets), 2)
        comp_amount = round(sum(_ticket_amount(t) for t in comp_tickets), 2)
        rows = [
            ["Shift Close Report", business_name],
            ["Organization ID", org_id],
            ["Generated At", datetime.now().isoformat(timespec="seconds")],
            [],
            ["Metric", "Value"],
            ["Gross Sales", f"{gross:.2f}"],
            ["Orders Count", total_orders],
            ["Average Order", f"{avg_order:.2f}"],
            ["Open Tables", open_tables],
            ["Open Kitchen Tickets", open_tickets],
            ["Voids (#)", len(void_tickets)],
            ["Voids Amount", f"{void_amount:.2f}"],
            ["Comps (#)", len(comp_tickets)],
            ["Comps Amount", f"{comp_amount:.2f}"],
            [],
            ["Cash Reconciliation", ""],
            ["Opening Cash", f"{opening:.2f}"],
            ["Paid Out", f"{paid_out:.2f}"],
            ["Expected Cash", f"{expected_cash:.2f}"],
            ["Actual Cash", f"{actual:.2f}"],
            ["Variance", f"{variance:.2f}"],
            ["Manager Note", shift_note.value or ""],
        ]
        shift_summary_t.value = (
            f"Expected cash {expected_cash:,.2f} | "
            f"Actual {actual:,.2f} | "
            f"Variance {variance:,.2f} | "
            f"Void {void_amount:,.2f} | Comp {comp_amount:,.2f}"
        )
        shift_summary_t.color = RED if abs(variance) >= 0.01 else GREEN
        return rows

    def export_shift(_):
        try:
            rows = build_shift_rows()
            pending_export["rows"] = rows
            page.run_task(_do_export_shift)
        except Exception as e:
            err_t.value = str(e)
            ok_t.value = ""
            page.update()

    def _store_signature(store: dict) -> tuple:
        orders = store.get("client_orders", [])
        tickets = store.get("tickets", [])
        tables = store.get("tables", [])
        settlements = store.get("settlement_tickets", [])
        last_order = orders[-1] if orders else {}
        last_ticket = tickets[-1] if tickets else {}
        last_settlement = settlements[-1] if settlements else {}
        return (
            len(orders),
            len(tickets),
            len(tables),
            len(settlements),
            str(last_order.get("id") or ""),
            str(last_order.get("status") or ""),
            str(last_ticket.get("id") or ""),
            str(last_ticket.get("status") or ""),
            str(last_settlement.get("id") or ""),
            str(last_settlement.get("status") or ""),
        )

    async def _poll_store_updates():
        nonlocal data
        last_sig = _store_signature(data)
        while True:
            try:
                await asyncio.sleep(3)
                fresh = _load_store(org_id)
                if not isinstance(fresh, dict):
                    continue
                fresh_sig = _store_signature(fresh)
                if fresh_sig == last_sig:
                    continue
                data = fresh
                _normalize_store()
                refresh_form_options()
                refresh_metrics()
                refresh_tables()
                refresh_tickets()
                refresh_menu()
                refresh_served_items()
                refresh_client_orders()
                refresh_settlement_tickets()
                refresh_settlement_history()
                refresh_ready_board()
                refresh_floor_map()
                last_sig = _store_signature(data)
                page.update()
            except Exception:
                # Keep polling even if one cycle fails due to a transient UI state.
                pass

    station_filter_dd.on_change = _guard_action(lambda _: (refresh_tickets(), page.update()), "Kitchen filter")
    floor_filter_dd.on_change = _guard_action(lambda _: (refresh_floor_map(), page.update()), "Floor filter")

    def _on_map_table_change(_):
        table_obj = next(
            (t for t in data.get("tables", []) if str(t.get("id") or "") == str(map_table_dd.value or "")),
            {},
        )
        map_section_dd.value = str(table_obj.get("section") or "main")
        map_x.value = str(_to_int(table_obj.get("map_x", 50), 50))
        map_y.value = str(_to_int(table_obj.get("map_y", 50), 50))
        page.update()

    map_table_dd.on_change = _guard_action(_on_map_table_change, "Map table select")

    def save_table_layout(_):
        if not map_table_dd.value:
            err_t.value = "Select table for layout."
            ok_t.value = ""
            page.update()
            return
        try:
            x = max(0, min(100, int(map_x.value or 50)))
            y = max(0, min(100, int(map_y.value or 50)))
        except ValueError:
            err_t.value = "Map X/Y must be numeric."
            ok_t.value = ""
            page.update()
            return
        for t in data["tables"]:
            if t["id"] == map_table_dd.value:
                t["section"] = (map_section_dd.value or "main").lower()
                t["map_x"] = x
                t["map_y"] = y
                t["updated_at"] = datetime.now().isoformat()
                break
        _save_store(org_id, data)
        ok_t.value = "Table floor position updated."
        err_t.value = ""
        refresh_tables()
        refresh_floor_map()
        page.update()

    try:
        refresh_form_options()
        refresh_metrics()
        refresh_tables()
        refresh_tickets()
        refresh_menu()
        refresh_served_items()
        refresh_client_orders()
        refresh_settlement_tickets()
        refresh_settlement_history()
        refresh_ready_board()
        refresh_floor_map()
        page.run_task(_poll_store_updates)
    except Exception as e:
        err_t.value = f"Initial restaurant load recovered with warning: {e}"
        ok_t.value = ""

    kpi = ft.ResponsiveRow(
        [
            ft.Container(col={"sm": 6, "md": 4}, content=kpi_tables),
            ft.Container(col={"sm": 6, "md": 4}, content=kpi_tickets),
            ft.Container(col={"sm": 6, "md": 4}, content=kpi_orders),
        ],
        spacing=8,
        run_spacing=8,
    )

    menu_items = _served_items(active_only=True)[:8]
    menu_preview = ft.Column(
        [ft.Text("No menu items yet. Add products in Inventory to build your menu.", color=P("muted"), size=12)]
        if not menu_items
        else [
            ft.Row(
                [
                    _food_image(p.get("image_url"), 44, 44),
                    ft.Text(p.get("name", ""), color=P("text"), size=12, expand=True),
                    ft.Text(f'{float(p.get("price", 0)):,.2f}', color=P("muted"), size=12),
                ],
                spacing=8,
            )
            for p in menu_items
        ],
        spacing=6,
    )

    catalog_tab = ft.Column(
        [
            panel(
                ft.Column(
                    [
                        ft.Text("Served Items Catalog (Restaurant Menu Base)", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                        ft.Text(
                            "Keep Inventory for raw materials. Add finished dishes/drinks here for service. "
                            "Inventory link is optional until you want automatic sales posting from the kitchen or settlement.",
                            color=P("muted"),
                            size=12,
                        ),
                        ft.Row([served_name, served_price, served_station_dd, served_inventory_dd], spacing=10),
                        ft.Row(
                            [
                                served_image,
                                ft.Button(
                                    "Upload Photo",
                                    icon=ft.Icons.UPLOAD_FILE_OUTLINED,
                                    on_click=lambda _: page.run_task(pick_served_image),
                                    style=ft.ButtonStyle(
                                        bgcolor=PRIMARY,
                                        color=P("white"),
                                        shape=ft.RoundedRectangleBorder(radius=8),
                                    ),
                                ),
                                ft.Button(
                                    "Direct to Storage",
                                    icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                                    visible=direct_upload_enabled(page),
                                    on_click=lambda _: page.run_task(pick_served_image_direct),
                                    style=ft.ButtonStyle(
                                        bgcolor=P("accent"),
                                        color=PRIMARY,
                                        shape=ft.RoundedRectangleBorder(radius=8),
                                    ),
                                ),
                                ft.Button(
                                    "Use Uploaded Photo",
                                    icon=ft.Icons.CHECK_CIRCLE_OUTLINED,
                                    visible=direct_upload_enabled(page),
                                    on_click=lambda _: page.run_task(apply_served_direct_upload),
                                    style=ft.ButtonStyle(
                                        bgcolor=P("accent"),
                                        color=GREEN,
                                        shape=ft.RoundedRectangleBorder(radius=8),
                                    ),
                                ),
                            ],
                            spacing=10,
                        ),
                        ft.Row([served_file_t], spacing=8),
                        *(
                            [ft.Row([btn_primary("Add Served Item", icon=ft.Icons.RESTAURANT_OUTLINED, on_click=_guard_action(add_served_item, "Add served item"), color=PRIMARY)], spacing=8)]
                            if can("catalog_manage")
                            else [ft.Text("Catalog is read-only for your role.", color=P("muted"), size=11)]
                        ),
                        served_items_col,
                    ],
                    spacing=10,
                ),
                padding=14,
            ),
            panel(
                ft.Column(
                    [
                        ft.Text("Served Items Snapshot", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                        ft.Text("Top active served items from your restaurant catalog.", color=P("muted"), size=12),
                        menu_preview,
                    ],
                    spacing=10,
                ),
                padding=14,
            ),
        ],
        spacing=14,
        tight=True,
        expand=False,
    )

    menu_qr_tab = ft.Column(
        [
            *(
                [
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text("Today's Menu (Client sees this after QR scan)", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                                ft.Text("Set today's active dishes. QR client ordering is restricted to this menu.", color=P("muted"), size=12),
                                ft.Row(
                                    [menu_pick_dd]
                                    + (
                                        [
                                            btn_primary("Add Menu Item", icon=ft.Icons.RESTAURANT_MENU_OUTLINED, on_click=_guard_action(add_menu_item, "Add menu item"), color=GREEN),
                                            ft.OutlinedButton("Clear Today Menu", on_click=_guard_action(clear_menu, "Clear day menu")),
                                        ]
                                        if can("menu_manage")
                                        else []
                                    ),
                                    spacing=8,
                                ),
                                menu_col,
                            ],
                            spacing=10,
                        ),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=16,
                        padding=ft.Padding.all(14),
                    )
                ]
                if can("menu")
                else []
            ),
            *(
                [
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text("Client QR Orders -> Waiter Notifications", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                                ft.Text("When a client scans QR and orders, it appears here for waiter action.", color=P("muted"), size=12),
                                waiter_alert_t,
                                ft.Row([order_table_dd, order_product_dd, order_qty, order_channel_dd, prep_sla], spacing=10),
                                order_note,
                                ft.Row([btn_primary("Place Client QR Order", icon=ft.Icons.QR_CODE_SCANNER_OUTLINED, on_click=place_client_qr_order, color=PRIMARY)], spacing=8),
                                orders_col,
                            ],
                            spacing=10,
                        ),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=16,
                        padding=ft.Padding.all(14),
                    ),
                ]
                if can("qr_orders")
                else []
            ),
            *(
                [
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text("Cashier Payment Approval Tickets", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                                ft.Text(
                                    "Create a payment ticket with full pricing details, then approve paid orders from this queue.",
                                    color=P("muted"),
                                    size=12,
                                ),
                                ft.Row([settlement_table_dd, settlement_method_dd], spacing=10),
                                ft.Row(
                                    [
                                        (
                                            btn_primary(
                                                "Create Payment Ticket",
                                                icon=ft.Icons.RECEIPT_LONG_OUTLINED,
                                                on_click=_guard_action(create_payment_ticket, "Create payment ticket"),
                                                color=BLUE,
                                            )
                                            if can("qr_orders")
                                            else ft.Text(
                                                "Only waiter/cashier roles can create payment tickets.",
                                                color=P("muted"),
                                                size=11,
                                            )
                                        )
                                    ],
                                    spacing=8,
                                ),
                                settlement_tickets_col,
                                ft.Text("Approved Payment Tickets", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                                settlement_history_col,
                            ],
                            spacing=10,
                        ),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=16,
                        padding=ft.Padding.all(14),
                    ),
                ]
                if can("qr_orders") or can("settlement")
                else []
            ),
        ],
        spacing=14,
        tight=True,
        expand=False,
    )

    tables_floor_tab = ft.Column(
        [
            *(
                [ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Smart QR Table Ordering", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                        ft.Text("Create QR ordering points per table/zone. Guests scan and place orders quickly.", color=P("muted"), size=12),
                        ft.Row([f_table, f_seats, f_zone], spacing=10),
                        ft.Row([btn_primary("Add Table QR", icon=ft.Icons.QR_CODE_2_OUTLINED, on_click=_guard_action(add_table, "Add table"), color=PRIMARY)], spacing=10),
                        tables_col,
                    ],
                    spacing=10,
                ),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=16,
                padding=ft.Padding.all(14),
            )]
                if can("tables")
                else []
            ),
            *(
                [ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Floor Map Layout Mode", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                        ft.Text("Place tables by section for host/runner visibility and service routing.", color=P("muted"), size=12),
                        ft.Row([floor_filter_dd], spacing=10),
                        floor_map_col,
                        ft.Row([map_table_dd, map_section_dd, map_x, map_y], spacing=10),
                        ft.Row([btn_primary("Save Layout Position", icon=ft.Icons.MAP_OUTLINED, on_click=_guard_action(save_table_layout, "Save table layout"), color=BLUE)], spacing=8),
                    ],
                    spacing=10,
                ),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=16,
                padding=ft.Padding.all(14),
            )]
                if can("floor")
                else []
            ),
        ],
        spacing=14,
        tight=True,
        expand=False,
    )

    kitchen_tab = ft.Column(
        [
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Kitchen Queue", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                        ft.Text("Track prep flow: new -> in-prep -> ready by station.", color=P("muted"), size=12),
                        ft.Row([station_filter_dd], spacing=10),
                        ft.Row([table_dd, product_dd, f_ticket_qty, station_dd, status_dd], spacing=10),
                        f_ticket,
                        ft.Row(
                            (
                                [
                                    btn_primary("Add Ticket", icon=ft.Icons.RESTAURANT_MENU_OUTLINED, on_click=_guard_action(add_ticket, "Add ticket"), color=AMBER),
                                    btn_primary("Create Invoice for Table", icon=ft.Icons.RECEIPT_LONG_OUTLINED, on_click=create_invoice_for_table, color=PRIMARY),
                                ]
                                if can("kitchen_manage")
                                else []
                            )
                            + (
                                [btn_primary("Close Table Tab", icon=ft.Icons.POINT_OF_SALE_OUTLINED, on_click=_guard_action(close_table_tab, "Close table tab"), color=GREEN)]
                                if can("settlement")
                                else []
                            )
                            + (
                                [ft.OutlinedButton("Clear Table Tickets", on_click=_guard_action(clear_table_tickets, "Clear table tickets"))]
                                if can("kitchen_manage")
                                else []
                            ),
                            spacing=8,
                        ),
                        tickets_col,
                    ],
                    spacing=10,
                ),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=16,
                padding=ft.Padding.all(14),
            ),
            panel(ready_board_col, padding=14),
        ],
        spacing=14,
        tight=True,
        expand=False,
    )

    shift_tab = ft.Column(
        [
            panel(
                ft.Column(
                    [
                        ft.Text("Shift Close (Industry Standard)", color=P("text"), size=13, weight=ft.FontWeight.W_600),
                        ft.Text("Includes sales summary + cash reconciliation (expected vs actual).", color=P("muted"), size=12),
                        ft.Row([shift_opening, shift_paid_out, shift_actual], spacing=10),
                        shift_note,
                        ft.Row([btn_primary("Export Shift Report (CSV)", icon=ft.Icons.ASSESSMENT_OUTLINED, on_click=_guard_action(export_shift, "Export shift report"), color=BLUE), shift_summary_t], spacing=10),
                    ],
                    spacing=10,
                ),
                padding=14,
            ),
        ],
        spacing=14,
        tight=True,
        expand=False,
    )
    if not can("shift"):
        shift_tab.controls = [
            panel(
                ft.Text("You do not have permission to view Shift Close.", color=P("muted"), size=12),
                padding=14,
            )
        ]

    tab_specs = []
    if can("catalog"):
        tab_specs.append(("Catalog", ft.Icons.RESTAURANT_MENU_OUTLINED, catalog_tab))
    if can("menu") or can("qr_orders"):
        tab_specs.append(("Menu & QR", ft.Icons.QR_CODE_2_OUTLINED, menu_qr_tab))
    if can("tables") or can("floor"):
        tab_specs.append(("Tables & Floor", ft.Icons.TABLE_BAR_OUTLINED, tables_floor_tab))
    if can("kitchen"):
        tab_specs.append(("Kitchen", ft.Icons.KITCHEN_OUTLINED, kitchen_tab))
    if can("shift"):
        tab_specs.append(("Shift", ft.Icons.ASSESSMENT_OUTLINED, shift_tab))
    if not tab_specs:
        tab_specs.append(("Overview", ft.Icons.INFO_OUTLINE, menu_qr_tab))

    tab_index = [0]
    tab_host = ft.Container(content=tab_specs[0][2], expand=False)

    def _tab_btn(label: str, icon: str, idx: int) -> ft.Control:
        active = tab_index[0] == idx
        return ft.Button(
            label,
            icon=icon,
            on_click=lambda _: _switch_tab(idx),
            style=ft.ButtonStyle(
                bgcolor=PRIMARY if active else P("accent"),
                color=P("white") if active else P("text"),
                shape=ft.RoundedRectangleBorder(radius=12),
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                text_style=ft.TextStyle(weight=ft.FontWeight.W_600),
            ),
        )

    def _switch_tab(idx: int):
        tab_index[0] = idx
        tab_host.content = tab_specs[idx][2]
        tab_buttons.controls = [
            ft.Container(expand=1, content=_tab_btn(lbl, ic, i))
            for i, (lbl, ic, _) in enumerate(tab_specs)
        ]
        page.update()

    tab_buttons = ft.Row(
        [ft.Container(expand=1, content=_tab_btn(lbl, ic, i)) for i, (lbl, ic, _) in enumerate(tab_specs)],
        spacing=8,
        alignment=ft.MainAxisAlignment.START,
    )

    return ft.Column(
        [
            section_title("Restaurant Operations"),
            ft.Text(f"{business_name}: Smart QR ordering, table management, and kitchen queue.", color=P("muted"), size=12),
            divider(),
            panel(kpi, padding=14),
            ft.Row([sync_status_t], spacing=8),
            ft.Row([err_t, ok_t], spacing=10, wrap=True),
            tab_buttons,
            tab_host,
        ],
        spacing=14,
        tight=True,
        expand=False,
    )
