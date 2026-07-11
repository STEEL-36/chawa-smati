import json
import os
import socket
import sys
import asyncio
from datetime import datetime, timedelta

_LEGACY = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_LEGACY)
sys.path.insert(0, _ROOT)
sys.path.insert(0, _LEGACY)
os.chdir(_ROOT)

import flet as ft  # type: ignore
from database.db import init_db
from utils.org_settings import get_org_setting, set_org_setting
from utils.storage import resolve_stored_path
from utils.security import public_registration_allowed, is_production, safe_user_message
from utils.qr_signing import verify_restaurant_table
from utils.request_context import set_client_ip
from utils.app_branding import APP_NAME, APP_LOGO, merge_branding, resolve_ui_logo_url
from services.services import (
    AuthService, UserManagementService,
    InventoryService, SalesService,
    ExpenseService, ExpenseLimitService,
    FinanceService, InvoiceService,
    AccountsService, HRService,
    CompanyLogoService, StaffDocumentService,
    LetterTemplateService, ClaimRoutingService,
)
from ui.theme_state import set_mode, get_mode, toggle
from ui.landing import build_landing
from ui.auth_views import build_login, build_register, build_onboarding
from ui.main_views import (
    build_dashboard, build_inventory,
    build_sales, build_expenses,
)
from ui.invoice_view import build_invoices
from ui.accounts_view import build_accounts
from ui.hr_view import build_hr
from ui.users_view import build_users
from ui.settings_view import build_settings
from ui.claims_view import build_my_claims
from ui.documents_view import build_documents
from ui.restaurant_view import build_restaurant_ops
from ui.manager_view import build_manager_hub  # type: ignore
from ui.crm_view import build_crm
from ui.brand_mark import brand_logo, clear_logo_cache
from ui.responsive import layout_tier, content_padding, viewport_width, SHELL_SIDEBAR_WIDTH, SHELL_RAIL_WIDTH
from ui.mobile_shell import (
    build_bottom_navigation_bar,
    build_quick_action_bar,
    bottom_nav_index_from_keys,
)
from ui.theme import P, themed_dropdown, set_brand_primary, sync_page_theme
from models.models import ROLE_LABELS, ROLE_ACCESS

CURRENCY_SYMBOLS = {
    "USD": "$", "TZS": "TSh ", "KES": "KSh ",
    "UGX": "USh ", "ZAR": "R ", "NGN": "₦",
    "GHS": "GH₵", "EUR": "€", "GBP": "£", "INR": "₹",
}

# All nav items with required module access
ALL_NAV = [
    ("dashboard",  "Dashboard",    ft.Icons.DASHBOARD_OUTLINED,    "dashboard"),
    ("manager",    "Manager Ops",  ft.Icons.ADMIN_PANEL_SETTINGS_OUTLINED, "manager"),
    ("inventory",  "Inventory",    ft.Icons.INVENTORY_2_OUTLINED,  "inventory"),
    ("sales",      "Sales",        ft.Icons.POINT_OF_SALE_OUTLINED,"sales"),
    ("crm",        "CRM",          ft.Icons.SUPERVISED_USER_CIRCLE_OUTLINED, "crm"),
    ("expenses",   "Expenses",     ft.Icons.RECEIPT_LONG_OUTLINED, "expenses"),
    ("invoices",   "Invoices",     ft.Icons.DESCRIPTION_OUTLINED,  "invoices"),
    ("claims",     "My Claims",    ft.Icons.REQUEST_PAGE_OUTLINED, "claims"),
    ("accounts",   "Accounts",     ft.Icons.ACCOUNT_BALANCE_OUTLINED, "accounts"),
    ("hr",         "Human Resources", ft.Icons.PEOPLE_OUTLINED,    "hr"),
    ("users",      "Staff Accounts", ft.Icons.MANAGE_ACCOUNTS_OUTLINED, "users"),
    ("documents",  "Documents",    ft.Icons.FOLDER_OUTLINED,       "documents"),
    ("settings",   "Admin Portal", ft.Icons.SETTINGS_OUTLINED,     "settings"),
]

def _is_restaurant(profile) -> bool:
    bt = (getattr(profile, "business_type", "") or "").strip().lower()
    return bt in ("restaurant / food", "restaurant", "food", "food service")

SCREENS = {
    "pick": "pick", "land": "land",
    "login": "login", "reg": "reg",
    "onboard": "onboard", "app": "app",
}


_DB_INITIALIZED = False


def _startup_init_db() -> None:
    """Run schema migrations once per process — not on every browser session."""
    global _DB_INITIALIZED
    if _DB_INITIALIZED:
        return
    init_db()
    _DB_INITIALIZED = True


def main(page: ft.Page):
    # Schema init runs once at process startup (see __main__), not per browser session.
    if not _DB_INITIALIZED:
        page.title = APP_NAME
        page.padding = 20
        page.add(
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text(
                            "Startup configuration error",
                            size=20,
                            weight=ft.FontWeight.BOLD,
                            color="#DC2626",
                        ),
                        ft.Text("Database was not initialized at server startup.", size=13),
                        ft.Text(
                            "Restart the server or set DATABASE_URL correctly.",
                            size=12,
                            color="#475569",
                        ),
                    ],
                    spacing=10,
                ),
                border=ft.Border.all(1, "#E2E8F0"),
                border_radius=10,
                padding=16,
            )
        )
        return
    page.title   = APP_NAME
    page.padding = 0
    set_client_ip(getattr(page, "client_ip", None) or ("web-client" if getattr(page, "web", False) else "127.0.0.1"))
    set_mode("light")
    sync_page_theme(page)
    if not getattr(page, "web", False):
        try:
            page.window.width     = 1250
            page.window.height    = 860
            page.window.min_width = 1000
        except Exception:
            pass

    # ── Services ──────────────────────────────────────────────────────────────
    auth      = AuthService()
    user_mgmt = UserManagementService(auth)
    logo_svc    = CompanyLogoService(auth)
    doc_svc     = StaffDocumentService(auth)
    tmpl_svc    = LetterTemplateService(auth)
    routing_svc = ClaimRoutingService(auth)
    limits    = ExpenseLimitService(auth)
    inventory = InventoryService(auth)
    accounts  = AccountsService(auth)
    sales_svc = SalesService(inventory, auth, accounts)
    expenses  = ExpenseService(limits, auth)
    hr_svc    = HRService(auth)
    finance   = FinanceService(sales_svc, expenses, hr_svc)
    accounts.set_finance_service(finance)
    invoices  = InvoiceService(auth, accounts=accounts)

    root = ft.Column(expand=True, spacing=0, tight=True)
    page.add(ft.Container(content=root, expand=True, padding=0))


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

    def _render_fatal(title: str, detail: str) -> None:
        root.controls.clear()
        root.controls.append(
            ft.Container(
                expand=True,
                padding=ft.Padding.all(20),
                content=ft.Column(
                    [
                        ft.Text(title, color=P("red"), size=18, weight=ft.FontWeight.BOLD),
                        ft.Text(detail, color=P("muted"), size=12),
                        ft.Button(
                            "Back to Landing",
                            on_click=lambda _: show("land"),
                            style=ft.ButtonStyle(
                                bgcolor=P("primary"),
                                color=P("white"),
                                shape=ft.RoundedRectangleBorder(radius=10),
                            ),
                        ),
                    ],
                    spacing=10,
                ),
            )
        )
        page.update()

    def currency():
        profile = auth.current_profile
        if not profile: return "$"
        return CURRENCY_SYMBOLS.get(profile.currency,
                                     profile.currency + " ")

    def _public_menu_data(org_id: int) -> tuple[list[dict], str]:
        path = os.path.join("uploads", f"restaurant_ops_org_{org_id}.json")
        if not os.path.exists(path):
            return [], ""
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            day_menu = data.get("day_menu", {})
            menu_ids = {
                int(x) for x in day_menu.get("product_ids", [])
                if str(x).strip().isdigit()
            }
            served_items = data.get("served_items", [])
            rows = [
                x for x in served_items
                if _to_int(x.get("id", 0), 0) in menu_ids and x.get("active", True)
            ]
            return rows, str(day_menu.get("date") or "")
        except Exception:
            return [], ""

    def _restaurant_branding(org_id: int) -> dict:
        path = os.path.join("uploads", f"restaurant_ops_org_{org_id}.json")
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            b = data.get("branding", {}) or {}
            return {
                "brand_name": str(b.get("brand_name") or "").strip(),
                "legal_name": str(b.get("legal_name") or "").strip(),
                "tagline": str(b.get("tagline") or "").strip(),
                "accent_color": str(b.get("accent_color") or "").strip(),
                "logo_url": str(b.get("logo_url") or "").strip(),
                "contact": str(b.get("contact") or "").strip(),
                "support_email": str(b.get("support_email") or "").strip(),
                "tax_id": str(b.get("tax_id") or b.get("tin") or "").strip(),
                "invoice_address": str(b.get("invoice_address") or "").strip(),
                "footer_text": str(b.get("footer_text") or "").strip(),
            }
        except Exception:
            return {}

    def _org_branding(org_id: int) -> dict:
        """
        Global workspace branding. Falls back to legacy restaurant branding.
        Uploaded company logo (Admin → Company Logo) is merged for all PDFs/docs.
        """
        b = get_org_setting(org_id, "branding") or {}
        brand = {
            "brand_name": str(b.get("brand_name") or "").strip(),
            "legal_name": str(b.get("legal_name") or "").strip(),
            "tagline": str(b.get("tagline") or "").strip(),
            "accent_color": str(b.get("accent_color") or "").strip(),
            "logo_url": str(b.get("logo_url") or "").strip(),
            "contact": str(b.get("contact") or "").strip(),
            "support_email": str(b.get("support_email") or "").strip(),
            "tax_id": str(b.get("tax_id") or b.get("tin") or "").strip(),
            "invoice_address": str(b.get("invoice_address") or "").strip(),
            "footer_text": str(b.get("footer_text") or "").strip(),
        }
        if not any(brand.values()):
            brand = _restaurant_branding(org_id)
        uploaded_logo = CompanyLogoService.stored_path_for_org(org_id)
        if uploaded_logo:
            brand["logo_url"] = uploaded_logo
        elif brand.get("logo_url"):
            brand["logo_url"] = resolve_ui_logo_url(
                resolve_stored_path(brand["logo_url"])
            )
        brand["logo_url"] = resolve_ui_logo_url(brand.get("logo_url"))
        return brand

    def _restaurant_store_path(org_id: int) -> str:
        os.makedirs("uploads", exist_ok=True)
        return os.path.join("uploads", f"restaurant_ops_org_{org_id}.json")

    def _load_restaurant_store(org_id: int) -> dict:
        path = _restaurant_store_path(org_id)
        if not os.path.exists(path):
            return {
                "tables": [],
                "tickets": [],
                "client_orders": [],
                "day_menu": {"date": "", "product_ids": []},
                "invoice_by_table": {},
                "served_items": [],
                "branding": {},
            }
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
        data.setdefault("tables", [])
        data.setdefault("tickets", [])
        data.setdefault("client_orders", [])
        data.setdefault("day_menu", {"date": "", "product_ids": []})
        data.setdefault("invoice_by_table", {})
        data.setdefault("served_items", [])
        data.setdefault("branding", {})
        return data

    def _save_restaurant_store(org_id: int, data: dict) -> None:
        with open(_restaurant_store_path(org_id), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _slug(s: str) -> str:
        raw = "".join(ch.lower() if ch.isalnum() else "-" for ch in (s or "").strip())
        while "--" in raw:
            raw = raw.replace("--", "-")
        return raw.strip("-") or "table"

    def _next_token(prefix: str, items: list[dict]) -> str:
        day = datetime.now().strftime("%Y%m%d")
        c = 0
        for it in items:
            tok = str(it.get("token") or "")
            if tok.startswith(f"{prefix}-{day}-"):
                c += 1
        return f"{prefix}-{day}-{c + 1:03d}"

    def _find_table_by_slug(org_id: int, table_slug: str) -> dict | None:
        store = _load_restaurant_store(org_id)
        slug = (table_slug or "").strip().lower()
        for t in store.get("tables", []):
            order_url = str(t.get("order_url") or "").strip().lower()
            if order_url.endswith(f"/{slug}"):
                return t
            if _slug(str(t.get("name") or "")) == slug:
                return t
        return None

    def _build_public_menu(org_id: int, table_slug: str) -> ft.Control:
        items, menu_date = _public_menu_data(org_id)
        brand = _org_branding(org_id)
        table_obj = _find_table_by_slug(org_id, table_slug)
        table_id = str(table_obj.get("id") or "") if table_obj else ""
        table_name = str(table_obj.get("name") or table_slug)
        brand_name = brand.get("brand_name") or "Restaurant Day Menu"
        tagline = brand.get("tagline") or ""
        accent = brand.get("accent_color") or P("primary")
        logo_url = brand.get("logo_url") or ""
        contact = brand.get("contact") or ""
        footer = brand.get("footer_text") or ""
        menu_col = ft.Column(spacing=8)
        cart_col = ft.Column(spacing=6)
        status_col = ft.Column(spacing=6)
        cart: list[dict] = []
        menu_price_by_id = {
            _to_int(i.get("id", 0), 0): _to_float(i.get("price", 0), 0.0)
            for i in items
            if _to_int(i.get("id", 0), 0) > 0
        }
        menu_name_by_id = {
            _to_int(i.get("id", 0), 0): str(i.get("name") or "Menu Item")
            for i in items
            if _to_int(i.get("id", 0), 0) > 0
        }
        order_err = ft.Text("", color=P("red"), size=11)
        order_ok = ft.Text("", color=P("green"), size=11)
        customer_name_f = ft.TextField(
            label="Your name (optional)",
            dense=True,
            border_color=P("border"),
            color=P("text"),
            width=220,
        )
        note_f = ft.TextField(
            label="Notes (optional)",
            dense=True,
            border_color=P("border"),
            color=P("text"),
            multiline=True,
            min_lines=1,
            max_lines=3,
            expand=True,
        )
        total_t = ft.Text("Total: 0.00", color=P("text"), size=13, weight=ft.FontWeight.BOLD)

        def refresh_client_statuses() -> None:
            status_col.controls.clear()
            store = _load_restaurant_store(org_id)
            rows = [
                o for o in store.get("client_orders", [])
                if str(o.get("table_id") or "") == table_id and str(o.get("source") or "") == "qr-client"
            ]
            if not rows:
                status_col.controls.append(ft.Text("No active orders yet.", color=P("muted"), size=12))
                return
            rows = rows[-8:]
            status_label = {
                "new": "Pending Waiter",
                "accepted": "Accepted",
                "in-prep": "In Preparation",
                "ready": "Ready",
                "served": "Served",
                "void": "Cancelled",
                "comp": "Cancelled",
                "cancelled": "Cancelled",
            }
            status_color = {
                "new": P("amber"),
                "accepted": P("blue"),
                "in-prep": P("primary"),
                "ready": P("green"),
                "served": P("green"),
                "void": P("red"),
                "comp": P("red"),
                "cancelled": P("red"),
            }
            flow_steps = ["new", "accepted", "in-prep", "ready"]
            flow_labels = {
                "new": "Placed",
                "accepted": "Accepted",
                "in-prep": "In Prep",
                "ready": "Ready",
            }
            for o in rows:
                raw = str(o.get("status") or "new")
                label = status_label.get(raw, raw.title())
                color = status_color.get(raw, P("muted"))
                current_idx = flow_steps.index(raw) if raw in flow_steps else (3 if raw == "served" else -1)
                progress_row = ft.Row(
                    [
                        ft.Container(
                            content=ft.Text(
                                flow_labels[step],
                                color=P("white") if i <= current_idx else P("muted"),
                                size=9,
                                weight=ft.FontWeight.BOLD if i <= current_idx else ft.FontWeight.NORMAL,
                            ),
                            bgcolor=P("primary") if i <= current_idx else P("accent"),
                            border_radius=10,
                            padding=ft.Padding.symmetric(horizontal=6, vertical=3),
                        )
                        for i, step in enumerate(flow_steps)
                    ],
                    spacing=6,
                )
                status_col.controls.append(
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(f'{o.get("token","ORD")} • {o.get("product_name","Item")}', color=P("text"), size=12, expand=True),
                                        ft.Container(
                                            content=ft.Text(label, color=P("white"), size=10, weight=ft.FontWeight.BOLD),
                                            bgcolor=color,
                                            border_radius=20,
                                            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                        ),
                                    ],
                                    spacing=8,
                                ),
                                progress_row,
                            ],
                            spacing=6,
                        ),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                    )
                )

        def refresh_cart():
            cart_col.controls.clear()
            if not cart:
                cart_col.controls.append(ft.Text("No items selected yet.", color=P("muted"), size=12))
                total_t.value = "Total: 0.00"
                return
            total = 0.0
            for c in cart:
                item_id = _to_int(c.get("item_id", 0), 0)
                unit_price = menu_price_by_id.get(item_id, _to_float(c.get("unit_price", 0), 0.0))
                line_total = unit_price * _to_float(c.get("quantity", 0), 0.0)
                total += line_total

                cart_col.controls.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Text(f'{c.get("name", "Item")} x {_to_int(_to_float(c.get("quantity", 0), 0.0), 0)}', color=P("text"), size=12, expand=True),
                                ft.Text(f"{line_total:,.2f}", color=accent, size=12, weight=ft.FontWeight.BOLD),
                            ],
                            spacing=4,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                    )
                )
            total_t.value = f"Total: {total:,.2f}"

        def add_to_cart(item: dict):
            def fn(_):
                item_id = _to_int(item.get("id", 0), 0)
                existing = next((x for x in cart if _to_int(x.get("item_id", 0), 0) == item_id), None)
                if existing:
                    existing["quantity"] = _to_float(existing.get("quantity", 0), 0.0) + 1
                else:
                    cart.append(
                        {
                            "item_id": item_id,
                            "name": str(item.get("name") or "Menu Item"),
                            "unit_price": _to_float(item.get("price", 0), 0.0),
                            "quantity": 1.0,
                        }
                    )
                order_err.value = ""
                refresh_cart()
                page.update()
            return fn

        def place_order(_):
            order_err.value = ""
            order_ok.value = ""
            if not cart:
                order_err.value = "Please add at least one menu item."
                page.update()
                return
            if len(cart) > 20:
                order_err.value = "Too many items in one order. Please call staff."
                page.update()
                return
            if not table_id:
                order_err.value = "This QR table is not mapped yet. Please call staff."
                page.update()
                return
            store = _load_restaurant_store(org_id)
            table_now = next((t for t in store.get("tables", []) if str(t.get("id") or "") == table_id), None)
            if not table_now:
                order_err.value = "Table mapping not found. Please call staff."
                page.update()
                return
            hour_ago = (datetime.now() - timedelta(hours=1)).isoformat()
            recent_qr = [
                o for o in store.get("client_orders", [])
                if str(o.get("table_id") or "") == table_id
                and str(o.get("source") or "") == "qr-client"
                and str(o.get("created_at") or "") >= hour_ago
            ]
            if len(recent_qr) >= 15:
                order_err.value = "Too many orders from this table. Please call staff."
                page.update()
                return
            note = (note_f.value or "").strip()
            cust = (customer_name_f.value or "").strip()
            now = datetime.now().isoformat()
            for c in cart:
                qty = _to_int(_to_float(c.get("quantity", 0), 0.0), 0)
                if qty <= 0:
                    continue
                item_id = _to_int(c.get("item_id") or 0, 0)
                product_name = menu_name_by_id.get(item_id, str(c.get("name") or "Item"))
                unit_price = menu_price_by_id.get(item_id, _to_float(c.get("unit_price", 0), 0.0))
                title = f'{table_now.get("name", "Table")}: {qty} x {product_name}'
                if note:
                    title = f"{title} — {note}"
                if cust:
                    title = f"{cust} • {title}"
                store.setdefault("client_orders", []).append(
                    {
                        "id": f"ord-{int(datetime.now().timestamp() * 1000)}-{_to_int(c.get('item_id', 0), 0)}",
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
                )
            for t in store.get("tables", []):
                if str(t.get("id") or "") == table_id:
                    t["status"] = "occupied"
                    t["updated_at"] = now
                    break
            _save_restaurant_store(org_id, store)
            cart.clear()
            note_f.value = ""
            order_ok.value = "Order sent. A waiter will confirm shortly."
            refresh_cart()
            refresh_client_statuses()
            page.update()

        if not items:
            menu_col.controls.append(ft.Text("Today's menu is not set yet.", color=P("muted"), size=13))
        else:
            for i in items:
                menu_col.controls.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                (
                                    ft.Image(
                                        src=str(i.get("image_url", "")).strip(),
                                        width=58, height=58, fit="cover",
                                        border_radius=10,
                                    )
                                    if str(i.get("image_url", "")).strip()
                                    else ft.Container(
                                        width=58, height=58, border_radius=10,
                                        bgcolor=P("accent"),
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Icon(ft.Icons.RESTAURANT_OUTLINED, color=P("muted"), size=18),
                                    )
                                ),
                                ft.Column(
                                    [
                                        ft.Text(str(i.get("name", "Menu Item")), color=P("text"), size=14, weight=ft.FontWeight.W_600),
                                        ft.Text(str(i.get("station", "kitchen")), color=P("muted"), size=11),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                                ft.Column(
                                    [
                                        ft.Text(f'{_to_float(i.get("price", 0), 0.0):,.2f}', color=accent, size=14, weight=ft.FontWeight.BOLD),
                                        ft.Button(
                                            "Add",
                                            icon=ft.Icons.ADD_SHOPPING_CART_OUTLINED,
                                            height=32,
                                            on_click=add_to_cart(i),
                                            style=ft.ButtonStyle(
                                                bgcolor=accent,
                                                color=P("white"),
                                                shape=ft.RoundedRectangleBorder(radius=8),
                                            ),
                                        ),
                                    ],
                                    spacing=4,
                                    horizontal_alignment=ft.CrossAxisAlignment.END,
                                ),
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=12,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    )
                )
        refresh_cart()
        refresh_client_statuses()
        expected_route = f"restaurant-order/{org_id}/{table_slug}"

        async def _poll_client_statuses():
            while True:
                await asyncio.sleep(5)
                route_now = (page.route or "").strip("/")
                if f"restaurant-order/{org_id}/{table_slug}" not in route_now:
                    break
                refresh_client_statuses()
                page.update()

        try:
            page.run_task(_poll_client_statuses)
        except Exception:
            pass

        return ft.Container(
            expand=True,
            bgcolor=P("bg"),
            padding=ft.Padding.all(16),
            content=ft.Column(
                [
                    *([ft.Image(src=logo_url, width=84, height=84, fit="contain")] if logo_url else []),
                    ft.Text(brand_name, color=P("text"), size=24, weight=ft.FontWeight.BOLD),
                    *([ft.Text(tagline, color=P("muted"), size=12)] if tagline else []),
                    ft.Text(f"Table: {table_name}", color=P("muted"), size=12),
                    ft.Text(f"Date: {menu_date or 'Today'}", color=P("muted"), size=12),
                    *([ft.Text(contact, color=P("muted"), size=12)] if contact else []),
                    ft.Divider(height=12, color=P("border")),
                    ft.Text("Menu", color=P("text"), size=14, weight=ft.FontWeight.BOLD),
                    menu_col,
                    ft.Divider(height=12, color=P("border")),
                    ft.Text("Your Order", color=P("text"), size=14, weight=ft.FontWeight.BOLD),
                    customer_name_f,
                    note_f,
                    cart_col,
                    total_t,
                    ft.Button(
                        "Place Order",
                        icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                        on_click=place_order,
                        style=ft.ButtonStyle(
                            bgcolor=accent,
                            color=P("white"),
                            shape=ft.RoundedRectangleBorder(radius=10),
                        ),
                    ),
                    order_err,
                    order_ok,
                    ft.Divider(height=10, color=P("border")),
                    ft.Row(
                        [
                            ft.Text("Order Status", color=P("text"), size=14, weight=ft.FontWeight.BOLD, expand=True),
                            ft.OutlinedButton(
                                "Refresh Status",
                                icon=ft.Icons.REFRESH_OUTLINED,
                                on_click=lambda _: (refresh_client_statuses(), page.update()),
                            ),
                        ],
                        spacing=8,
                    ),
                    status_col,
                    *([ft.Divider(height=10, color=P("border")), ft.Text(footer, color=P("muted"), size=11)] if footer else []),
                ],
                spacing=10,
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            ),
        )

    def show(screen: str):
        try:
            sync_page_theme(page)
            if screen != "app":
                page.appbar = None
                page.drawer = None
                page.navigation_bar = None
            root.controls.clear()
            org_brand = merge_branding(
                _org_branding(auth.organization_id) if auth.organization_id else {}
            )
            set_brand_primary(org_brand.get("accent_color"))
            page.bgcolor = P("bg")
            allow_public_register = public_registration_allowed()

            if screen == "land":
                root.controls.append(build_landing(
                    on_login=lambda: show("login"),
                    on_register=(lambda: show("reg")) if allow_public_register else None,
                    allow_register=allow_public_register,
                    theme_mode=get_mode(),
                    on_toggle_theme=lambda: (toggle(), sync_page_theme(page), show("land")),
                    branding=org_brand,
                    page=page,
                ))

            elif screen == "login":
                root.controls.append(build_login(
                    auth=auth,
                    on_success=lambda u: after_login(),
                    on_register=(lambda: show("reg")) if allow_public_register else None,
                    on_landing=lambda: show("land"),
                    page=page,
                    allow_register=allow_public_register,
                    branding=org_brand,
                ))

            elif screen == "reg":
                if not allow_public_register:
                    show("login")
                    return
                root.controls.append(build_register(
                    auth=auth,
                    on_success=lambda u: show("onboard"),
                    on_login=lambda: show("login"),
                    on_landing=lambda: show("land"),
                    page=page,
                    branding=org_brand,
                ))

            elif screen == "onboard":
                root.controls.append(build_onboarding(
                    auth=auth,
                    on_complete=lambda: show("app"),
                    page=page,
                    branding=org_brand,
                ))

            elif screen == "app":
                body, chrome = build_app()
                root.controls.append(body)
                page.appbar = chrome.get("appbar")
                page.drawer = chrome.get("drawer")
                page.navigation_bar = chrome.get("navigation_bar")

            else:
                show("land")
                return

            page.update()
        except Exception as e:
            _render_fatal("Screen failed to load", str(e))

    def _parse_public_restaurant_route(route_raw: str):
        """Return (org_id, table_slug) when route is a valid signed restaurant-order link."""
        raw = (route_raw or "").strip("/")
        query = ""
        if "?" in raw:
            raw, query = raw.split("?", 1)
        parts = [p for p in raw.split("/") if p]
        if len(parts) < 3 or parts[0] != "restaurant-order":
            return None
        try:
            org_id = int(parts[1])
        except Exception:
            return None
        table_slug = parts[2]
        exp = 0
        for chunk in query.split("&"):
            if chunk.startswith("exp="):
                try:
                    exp = int(chunk.split("=", 1)[1])
                except Exception:
                    exp = 0
        if len(parts) >= 4:
            token = parts[3]
            if not verify_restaurant_table(org_id, table_slug, token, exp=exp):
                return None
            return org_id, table_slug
        if is_production():
            return None
        return org_id, table_slug

    def _handle_public_route() -> bool:
        try:
            parsed = _parse_public_restaurant_route(page.route or "")
            if parsed:
                org_id, table_slug = parsed
                root.controls.clear()
                page.bgcolor = P("bg")
                root.controls.append(_build_public_menu(org_id, table_slug))
                page.update()
                return True
            route = (page.route or "").strip("/")
            if "restaurant-order/" in route and is_production():
                root.controls.clear()
                page.bgcolor = P("bg")
                root.controls.append(
                    ft.Container(
                        padding=20,
                        content=ft.Text(
                            "Invalid or expired table link.",
                            color=P("amber"),
                            size=16,
                            weight=ft.FontWeight.BOLD,
                        ),
                    )
                )
                page.update()
                return True
            return False
        except Exception as e:
            _render_fatal("Public page failed", str(e))
            return True

    def after_login():
        show("app" if auth.has_profile else "onboard")

    # Preserve current module across full app rerenders (e.g., theme toggle).
    last_app_key = ["dashboard"]
    # Deep links from Dashboard / Manager / Sales: open Accounts or CRM on a specific inner tab.
    pending_subtabs = {"accounts": None, "crm": None}
    shell_tier = [""]

    def _on_viewport_resize(_):
        if not auth.current_user or not root.controls:
            return
        if viewport_width(page) <= 0:
            return
        tier = layout_tier(page)
        if shell_tier[0] and tier != shell_tier[0]:
            show("app")
        shell_tier[0] = tier

    page.on_resize = _on_viewport_resize

    def build_app():
        chrome: dict = {"appbar": None, "drawer": None, "navigation_bar": None}
        shell_building = [True]
        user    = auth.current_user
        profile = auth.current_profile
        if not user:
            shell_building[0] = False
            return ft.Row([
                ft.Container(
                    expand=True,
                    padding=ft.Padding.all(20),
                    content=ft.Column(
                        [
                            ft.Text("Session expired", color=P("amber"), size=16, weight=ft.FontWeight.BOLD),
                            ft.Text("Please sign in again to continue.", color=P("muted"), size=12),
                            ft.Button(
                                "Go to Login",
                                on_click=lambda _: show("login"),
                                style=ft.ButtonStyle(bgcolor=P("primary"), color=P("white")),
                            ),
                        ],
                        spacing=10,
                    ),
                )
            ], expand=True), chrome
        biz     = profile.business_name if profile else "My Workspace"
        cur     = currency()
        allowed = user.allowed_modules
        is_restaurant = _is_restaurant(profile)
        raw_org_brand = (
            _org_branding(auth.organization_id or 0) if auth.organization_id else {}
        )
        org_brand = merge_branding(raw_org_brand)
        # Shell shows the workspace business — never default to system APP_NAME.
        brand_name = (raw_org_brand.get("brand_name") or "").strip() or biz
        brand_primary = org_brand.get("accent_color") or P("primary")
        org_logo_url = (raw_org_brand.get("logo_url") or "").strip()
        if org_logo_url in ("", APP_LOGO, "/assets/chawa_smati_logo.png"):
            org_logo_url = ""

        # ListView host: reliable scroll on Flet web without expand/Column grey slab.
        main_list = ft.ListView(
            expand=True,
            spacing=10,
            padding=0,
            auto_scroll=False,
        )
        main_host = ft.Container(
            content=main_list,
            alignment=ft.Alignment.TOP_LEFT,
            expand=True,
        )
        active_key = [last_app_key[0]]
        nav_btns   = []
        shell_nav  = [{}]

        def get_view(key):
            try:
                if user and not user.can_access(key):
                    return ft.Column([
                        ft.Text("Access denied", color=P("red"), size=16,
                                weight=ft.FontWeight.BOLD),
                        ft.Text(
                            "You do not have permission to open this section.",
                            color=P("muted"), size=13,
                        ),
                    ])
                if key == "dashboard":
                    return build_dashboard(
                        finance,
                        inventory,
                        cur,
                        auth=auth,
                        on_navigate=go,
                        page=page,
                    )
                elif key == "manager":
                    return build_manager_hub(
                        auth=auth,
                        sales_svc=sales_svc,
                        inv_svc=inventory,
                        hr_svc=hr_svc,
                        user_svc=user_mgmt,
                        logo_svc=logo_svc,
                        routing_svc=routing_svc,
                        limit_svc=limits,
                        accounts_svc=accounts,
                        page=page,
                        currency_symbol=cur,
                        on_navigate=go,
                    )
                elif key == "inventory":
                    return build_inventory(inventory, page, cur)
                elif key == "sales":
                    return build_sales(
                        sales_svc,
                        inventory,
                        user_mgmt,
                        auth,
                        invoices,
                        page,
                        cur,
                        on_navigate=go,
                    )
                elif key == "crm":
                    init = pending_subtabs.get("crm")
                    pending_subtabs["crm"] = None
                    return build_crm(
                        auth=auth,
                        page=page,
                        currency=cur,
                        initial_tab=init,
                    )
                elif key == "expenses":
                    return build_expenses(expenses, auth, page, cur)
                elif key == "invoices":
                    inv_brand = _org_branding(auth.organization_id or 0) if auth.organization_id else {}
                    return build_invoices(
                        invoices, inventory, auth, page,
                        currency_symbol=cur, business_name=biz,
                        invoice_branding=inv_brand,
                        logo_svc=logo_svc,
                    )
                elif key == "accounts":
                    init = pending_subtabs.get("accounts")
                    pending_subtabs["accounts"] = None
                    return build_accounts(
                        accounts,
                        page,
                        cur,
                        limit_svc=limits,
                        user_svc=user_mgmt,
                        auth=auth,
                        inv_svc=invoices,
                        hr_svc=hr_svc,
                        finance_svc=finance,
                        initial_tab=init,
                    )
                elif key == "claims":
                    return build_my_claims(hr_svc, auth, page, cur)
                elif key == "hr":
                    return build_hr(hr_svc, page, cur,
                                    current_user_id=user.id,
                                    current_user_role=user.role)
                elif key == "users":
                    return build_users(user_mgmt, limits, auth, sales_svc, page)
                elif key == 'documents':
                    # Build user_map for sender display
                    all_users = user_mgmt.get_all_users()
                    umap = {u.id: u.full_name for u in all_users}
                    return build_documents(
                        doc_svc, tmpl_svc, routing_svc,
                        page, user, umap)
                elif key == "settings":
                    return build_settings(
                        auth, user_svc=user_mgmt,
                        logo_svc=logo_svc,
                        routing_svc=routing_svc,
                        limit_svc=limits,
                        page=page,
                        accounts_svc=accounts)
                elif key == "restaurant":
                    return build_restaurant_ops(
                        inventory,
                        sales_svc,
                        invoices,
                        page,
                        org_id=auth.organization_id or 0,
                        business_name=biz,
                        current_user_id=user.id if user else None,
                        current_user_role=user.role if user else None,
                        on_navigate=go,
                    )
                return ft.Column([
                    ft.Text("Unknown section",
                            color=P("red"), size=14),
                    ft.Text(repr(key), color=P("muted"), size=12),
                ])
            except Exception as e:
                return ft.Column([
                    ft.Text("Error loading view",
                            color=P("red"), size=14),
                    ft.Text(safe_user_message(e), color=P("muted"), size=12),
                ])

        def go(key, subtab=None):
            active_key[0] = key
            last_app_key[0] = key
            if key in pending_subtabs:
                pending_subtabs[key] = subtab
            for btn_key, btn in nav_btns:
                on = btn_key == key
                btn.bgcolor = (P("accent") if on else "transparent")
                btn.content.controls[0].color = (
                    brand_primary if on else P("muted"))
                btn.content.controls[1].color = (
                    brand_primary if on else P("muted"))
                btn.content.controls[1].weight = (
                    ft.FontWeight.W_600 if on
                    else ft.FontWeight.NORMAL)
            idx = nav_keys.index(key) if key in nav_keys else 0
            shell_refs = shell_nav[0]
            if shell_refs.get("drawer") is not None:
                shell_refs["drawer"].selected_index = idx
            if shell_refs.get("rail") is not None:
                shell_refs["rail"].selected_index = idx
            mkeys = shell_refs.get("mobile_tab_keys") or []
            if shell_refs.get("bottom_nav") is not None and mkeys:
                shell_refs["bottom_nav"].selected_index = bottom_nav_index_from_keys(
                    mkeys, key,
                )
            main_list.controls.clear()
            main_list.controls.append(get_view(key))
            sync_page_theme(page)
            if not shell_building[0]:
                page.update()

        def nav_hover(btn_key: str, btn: ft.Container):
            def fn(e):
                try:
                    is_hover = str(getattr(e, "data", "")).lower() == "true"
                    is_active = active_key[0] == btn_key
                    if is_active:
                        btn.bgcolor = P("accent")
                        btn.content.controls[0].color = brand_primary
                        btn.content.controls[1].color = brand_primary
                        btn.content.controls[1].weight = ft.FontWeight.W_600
                    else:
                        btn.bgcolor = P("accent") if is_hover else "transparent"
                        btn.content.controls[0].color = P("text") if is_hover else P("muted")
                        btn.content.controls[1].color = P("text") if is_hover else P("muted")
                        btn.content.controls[1].weight = (
                            ft.FontWeight.W_500 if is_hover else ft.FontWeight.NORMAL
                        )
                    page.update()
                except Exception:
                    pass
            return fn

        # Build nav — only show modules this role can access
        nav_items = list(ALL_NAV)
        if is_restaurant:
            nav_items.insert(
                3,
                ("restaurant", "Restaurant Ops", ft.Icons.RESTAURANT_MENU_OUTLINED, "restaurant"),
            )

        nav_meta = []
        for key, label, icon, module in nav_items:
            if module not in allowed:
                if not (module == "restaurant" and is_restaurant):
                    continue
            if module == "restaurant" and not is_restaurant:
                continue
            btn = ft.Container(
                content=ft.Row([
                    ft.Icon(icon, color=P("muted"), size=18),
                    ft.Text(label, color=P("muted"), size=13),
                ], spacing=10),
                padding=ft.Padding.symmetric(
                    horizontal=12, vertical=9),
                border_radius=10,
                bgcolor="transparent",
                on_click=lambda e, k=key: go(k),
            )
            btn.on_hover = nav_hover(key, btn)
            nav_btns.append((key, btn))
            nav_meta.append((key, label, icon))

        def logout(_):
            auth.logout(); show("land")

        def do_toggle(_):
            toggle()
            sync_page_theme(page)
            show("app")

        def _switch_org(v):
            if v:
                try:
                    auth.switch_organization(int(v))
                    show("app")
                except ValueError:
                    pass

        nav_keys = [k for k, _, _ in nav_meta]

        def _selected_nav_index() -> int:
            try:
                return nav_keys.index(active_key[0])
            except ValueError:
                return 0

        def _nav_select(idx: int):
            if 0 <= idx < len(nav_keys):
                go(nav_keys[idx])

        def _brand_header(*, compact: bool = False) -> ft.Control:
            """Workspace identity — compact mark + wrapped business name."""
            mark_size = 40 if not compact else 36
            if org_logo_url:
                mark = ft.Container(
                    content=brand_logo(
                        src=org_logo_url,
                        system=False,
                        width=mark_size - 6,
                        height=mark_size - 6,
                        fallback_color=brand_primary,
                        fallback_size=18,
                    ),
                    width=mark_size,
                    height=mark_size,
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=12,
                    alignment=ft.Alignment.CENTER,
                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                )
            else:
                mark = ft.Container(
                    content=ft.Text(
                        "".join(w[0] for w in brand_name.split()[:2]).upper() or "B",
                        color=P("white"),
                        size=13 if not compact else 12,
                        weight=ft.FontWeight.BOLD,
                    ),
                    width=mark_size,
                    height=mark_size,
                    bgcolor=brand_primary,
                    border_radius=12,
                    alignment=ft.Alignment.CENTER,
                )
            name_col = ft.Column(
                [
                    ft.Text(
                        brand_name,
                        color=P("text"),
                        size=13 if not compact else 12,
                        weight=ft.FontWeight.W_600,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        tooltip=brand_name,
                    ),
                    ft.Text(
                        "Workspace",
                        color=P("muted"),
                        size=10,
                        visible=not compact,
                    ),
                ],
                spacing=1,
                tight=True,
                expand=True,
                alignment=ft.MainAxisAlignment.CENTER,
            )
            return ft.Container(
                content=ft.Row(
                    [mark, name_col],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=ft.Padding.symmetric(
                    horizontal=14 if not compact else 12,
                    vertical=16 if not compact else 12,
                ),
            )

        def _role_badge() -> ft.Control:
            return ft.Container(
                content=ft.Text(
                    ROLE_LABELS.get(user.role, user.role).upper(),
                    color=brand_primary, size=9,
                    weight=ft.FontWeight.BOLD,
                ),
                padding=ft.Padding.only(left=14, bottom=6),
            )

        def _workspace_switcher() -> list[ft.Control]:
            if len(auth.list_my_organizations()) <= 1:
                return []
            return [
                ft.Container(
                    content=themed_dropdown(
                        label="Workspace",
                        value=str(auth.organization_id),
                        options=[
                            ft.DropdownOption(key=str(oid), text=f"{nm} ({rl})")
                            for oid, nm, rl in auth.list_my_organizations()
                        ],
                        dense=True,
                        text_size=11,
                        on_select=lambda e: _switch_org(e.control.value),
                        border_color=P("border"),
                        bgcolor=P("surface"),
                    ),
                    padding=ft.Padding.only(left=8, right=8, bottom=8),
                ),
            ]

        def _theme_row() -> ft.Control:
            dark = get_mode() == "dark"
            return ft.Container(
                content=ft.Row([
                    ft.Icon(
                        ft.Icons.DARK_MODE_OUTLINED if dark else ft.Icons.LIGHT_MODE_OUTLINED,
                        color=P("muted"), size=15),
                    ft.Text(
                        "Dark mode" if dark else "Light mode",
                        color=P("muted"), size=11,
                        expand=True,
                    ),
                    ft.Switch(
                        value=dark,
                        on_change=do_toggle,
                        active_color=brand_primary,
                    ),
                ], spacing=8),
                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            )

        def _user_row(*, compact: bool = False) -> ft.Control:
            return ft.Container(
                content=ft.Row([
                    ft.CircleAvatar(
                        content=ft.Text(
                            user.full_name[0].upper(),
                            color=P("white"), size=11,
                            weight=ft.FontWeight.BOLD,
                        ),
                        bgcolor=brand_primary, radius=13,
                    ),
                    ft.Column([
                        ft.Text(
                            user.full_name.split()[0],
                            color=P("text"), size=11,
                            weight=ft.FontWeight.W_600,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Text(
                            profile.currency if profile else "—",
                            color=P("muted"), size=9,
                        ),
                    ], spacing=0, expand=True),
                    ft.IconButton(
                        ft.Icons.LOGOUT,
                        icon_color=P("muted"), icon_size=15,
                        tooltip="Logout", on_click=logout,
                    ),
                ], spacing=8),
                padding=ft.Padding.symmetric(
                    horizontal=10, vertical=8 if not compact else 4,
                ),
            )

        sidebar = ft.Container(
            content=ft.Column([
                _brand_header(),
                ft.Divider(height=1, color=P("border")),
                ft.Container(height=4),
                _role_badge(),
                *_workspace_switcher(),
                *[btn for _, btn in nav_btns],
                ft.Divider(height=1, color=P("border")),
                _theme_row(),
                ft.Divider(height=1, color=P("border")),
                _user_row(),
            ], spacing=2, expand=True, scroll=ft.ScrollMode.AUTO),
            bgcolor=P("nav"),
            border=ft.Border(right=ft.BorderSide(1, P("border"))),
            width=SHELL_SIDEBAR_WIDTH,
        )

        async def _open_drawer():
            await page.show_drawer()

        async def _drawer_pick(idx: int):
            _nav_select(idx)
            await page.close_drawer()

        def _drawer_change(e):
            page.run_task(_drawer_pick, e.control.selected_index)

        drawer = ft.NavigationDrawer(
            bgcolor=P("nav"),
            selected_index=_selected_nav_index(),
            on_change=_drawer_change,
            controls=[
                _brand_header(compact=True),
                _role_badge(),
                *_workspace_switcher(),
                ft.Divider(height=1, color=P("border")),
                *[
                    ft.NavigationDrawerDestination(icon=icon, label=label)
                    for _, label, icon in nav_meta
                ],
                ft.Divider(height=1, color=P("border")),
                _theme_row(),
                _user_row(compact=True),
            ],
        )

        rail = ft.NavigationRail(
            selected_index=_selected_nav_index(),
            label_type=ft.NavigationRailLabelType.SELECTED,
            min_width=SHELL_RAIL_WIDTH,
            bgcolor=P("nav"),
            indicator_color=brand_primary,
            leading=ft.Container(
                content=(
                    brand_logo(
                        src=org_logo_url,
                        system=False,
                        width=26,
                        height=26,
                        fallback_color=brand_primary,
                        fallback_size=14,
                    )
                    if org_logo_url
                    else ft.Text(
                        "".join(w[0] for w in brand_name.split()[:2]).upper() or "B",
                        color=brand_primary,
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        text_align=ft.TextAlign.CENTER,
                    )
                ),
                width=36,
                height=36,
                alignment=ft.Alignment.CENTER,
                padding=ft.Padding.only(top=6, bottom=4),
            ),
            destinations=[
                ft.NavigationRailDestination(icon=icon, label=label)
                for _, label, icon in nav_meta
            ],
            on_change=lambda e: _nav_select(e.control.selected_index),
            trailing=ft.Column(
                [_theme_row(), _user_row(compact=True)],
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
        shell_nav[0] = {"drawer": drawer, "rail": rail}

        # Start on preserved tab when possible; fallback to first allowed.
        if nav_btns:
            preferred = active_key[0]
            available = {k for k, _ in nav_btns}
            go(preferred if preferred in available else nav_btns[0][0])
        else:
            main_list.controls.append(
                ft.Column(
                    [
                        ft.Text(
                            "No modules available for your role.",
                            color=P("red"),
                            size=14,
                        ),
                        ft.Text(
                            "Ask an administrator to update your access.",
                            color=P("muted"), size=12,
                        ),
                    ],
                    spacing=10,
                    tight=True,
                )
            )

        shell_tier[0] = layout_tier(page)
        tier = shell_tier[0]
        if tier == "tablet" and len(nav_meta) < 2:
            tier = "desktop"
        pad = content_padding(page)
        main_pane = ft.Container(
            content=main_host,
            expand=True,
            padding=ft.Padding.all(pad),
            bgcolor=P("bg"),
        )

        if tier == "phone":
            chrome["drawer"] = drawer

            def _on_mobile_tab(key: str):
                go(key)

            bottom_nav, mobile_tab_keys = build_bottom_navigation_bar(
                nav_keys=nav_keys,
                get_active_key=lambda: active_key[0],
                on_select=_on_mobile_tab,
                on_more=lambda: page.run_task(_open_drawer),
                bgcolor=P("nav"),
                indicator_color=brand_primary,
            )
            shell_nav[0]["bottom_nav"] = bottom_nav
            shell_nav[0]["mobile_tab_keys"] = mobile_tab_keys
            chrome["navigation_bar"] = bottom_nav

            allowed_set = set(allowed or [])
            quick_bar = build_quick_action_bar(
                can_sales="sales" in allowed_set,
                can_expenses="expenses" in allowed_set,
                can_inventory="inventory" in allowed_set,
                on_record_sale=lambda: go("sales"),
                on_add_expense=lambda: go("expenses"),
                on_add_product=lambda: go("inventory"),
                primary_color=brand_primary,
                text_color=P("white"),
                surface_color=P("surface"),
                border_color=P("border"),
            )

            chrome["appbar"] = ft.AppBar(
                bgcolor=P("nav"),
                automatically_imply_leading=False,
                leading=ft.CircleAvatar(
                    content=ft.Text(
                        user.full_name[0].upper(),
                        color=P("white"),
                        size=12,
                        weight=ft.FontWeight.BOLD,
                    ),
                    bgcolor=brand_primary,
                    radius=16,
                ),
                title=ft.Text(
                    f"{user.full_name.split()[0]} · {brand_name}",
                    color=P("text"),
                    size=14,
                    weight=ft.FontWeight.W_600,
                    overflow=ft.TextOverflow.ELLIPSIS,
                ),
                actions=[
                    ft.IconButton(
                        ft.Icons.LOGOUT,
                        icon_color=P("muted"),
                        tooltip="Logout",
                        on_click=logout,
                    ),
                ],
            )

            phone_col: list[ft.Control] = [main_pane]
            if quick_bar is not None:
                phone_col.append(quick_bar)
            shell_building[0] = False
            return ft.Column(phone_col, expand=True, spacing=0), chrome

        if tier == "tablet":
            shell_building[0] = False
            return ft.Row(
                [
                    ft.Container(
                        content=rail,
                        bgcolor=P("nav"),
                        border=ft.Border(right=ft.BorderSide(1, P("border"))),
                    ),
                    main_pane,
                ],
                expand=True,
                spacing=0,
            ), chrome

        shell_building[0] = False
        return ft.Row([sidebar, main_pane], expand=True, spacing=0), chrome

    def _on_route_change(_):
        try:
            if not _handle_public_route():
                if not root.controls:
                    show("app" if auth.current_user else "land")
            elif not root.controls:
                show("land")
        except Exception as e:
            _render_fatal("Route handling failed", str(e))

    page.on_route_change = _on_route_change
    if not _handle_public_route():
        show("app" if auth.current_user else "land")
    elif not root.controls:
        show("land")


def _local_ipv4_addresses() -> list[str]:
    addrs: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in addrs:
                addrs.append(ip)
    except OSError:
        pass
    if not addrs:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(("8.8.8.8", 80))
                ip = s.getsockname()[0]
                if not ip.startswith("127."):
                    addrs.append(ip)
            finally:
                s.close()
        except OSError:
            pass
    return addrs


def _first_bindable_port(host: str, candidates: list[int]) -> int | None:
    for port in candidates:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, port))
            return port
        except OSError:
            continue
        finally:
            s.close()
    return None


if __name__ == "__main__":
    try:
        _startup_init_db()
        clear_logo_cache()
    except Exception as exc:
        raise SystemExit(f"Database startup failed: {exc}") from exc

    _host = "0.0.0.0"
    _explicit = os.environ.get("PORT") or os.environ.get("BIZTRACK_PORT")
    if _explicit is not None:
        _port = int(_explicit)
        if _first_bindable_port(_host, [_port]) is None:
            raise SystemExit(
                f"Port {_port} is already in use (e.g. another `python main.py`). "
                f"Stop that process or use a different port, e.g.  PORT=8081 python main.py"
            )
    else:
        _port = _first_bindable_port(_host, list(range(8080, 8091)))
        if _port is None:
            raise SystemExit(
                "No free port in 8080-8090. Stop other servers or set PORT, e.g.  PORT=8765 python main.py"
            )
    print(f"{APP_NAME} web (this PC):  http://127.0.0.1:{_port}/")
    for ip in _local_ipv4_addresses():
        print(f"{APP_NAME} web (network):  http://{ip}:{_port}/")
    print(f"Listening on {_host}:{_port}")
    print(
        "\n*** DEPRECATED: Flet UI is no longer the supported stack. ***\n"
        "Use:  python -m backend.run  &&  cd frontend && npm run dev\n"
        "See README.md\n"
    )
    from asgi_app import run_server

    run_server(main, host=_host, port=_port)
