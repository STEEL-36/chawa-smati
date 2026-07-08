#!/usr/bin/env python3
"""Capture real Chawa Smati module screenshots for the marketing landing page."""

from __future__ import annotations

import asyncio
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

import flet as ft  # noqa: E402
from PIL import Image  # noqa: E402

from database.db import (  # noqa: E402
    OrganizationMemberRow,
    OrganizationRow,
    UserRow,
    get_session,
    init_db,
)
from database.tenant_context import set_tenant_org_id  # noqa: E402
from models.models import ROLE_LABELS  # noqa: E402
from services.services import (  # noqa: E402
    AccountsService,
    AuthService,
    CompanyLogoService,
    ExpenseLimitService,
    ExpenseService,
    FinanceService,
    HRService,
    InventoryService,
    InvoiceService,
    SalesService,
    UserManagementService,
    _profile_from_org,
    _u_from_row,
)
from ui.accounts_view import build_accounts  # noqa: E402
from ui.hr_view import build_hr  # noqa: E402
from ui.invoice_view import build_invoices  # noqa: E402
from ui.main_views import build_dashboard, build_inventory, build_sales  # noqa: E402
from ui.theme import P, set_brand_primary, sync_page_theme  # noqa: E402
from ui.theme_state import set_mode  # noqa: E402
from utils.org_settings import get_org_setting  # noqa: E402
from utils.storage import resolve_stored_path  # noqa: E402
from utils.app_branding import merge_branding, resolve_ui_logo_url, APP_BRAND_BLUE  # noqa: E402

OUT = os.path.join(ROOT, "assets", "landing")
FRAME_W, FRAME_H = 880, 520
PAD = 36
INNER_W, INNER_H = FRAME_W - PAD * 2, FRAME_H - PAD * 2
FRAME_BG = "#EEF2F6"
CAPTURE_W, CAPTURE_H = 1180, 720

CURRENCY_SYMBOLS = {
    "USD": "$",
    "TZS": "TSh ",
    "KES": "KSh ",
    "UGX": "USh ",
    "ZAR": "R ",
    "NGN": "₦",
    "GHS": "GH₵",
    "EUR": "€",
    "GBP": "£",
    "INR": "₹",
}

SCENES: dict[str, str] = {
    "feature_reports.png": "dashboard",
    "feature_inventory.png": "inventory",
    "feature_invoices.png": "invoices",
    "feature_pos.png": "sales",
    "feature_accounting.png": "accounts",
    "feature_hr.png": "hr",
    "hero_pos.png": "sales",
    "hero_erp.png": "dashboard",
    "hero_ecom.png": "dashboard",
}

SIDEBAR_NAV = [
    ("dashboard", "Dashboard", ft.Icons.DASHBOARD_OUTLINED),
    ("inventory", "Inventory", ft.Icons.INVENTORY_2_OUTLINED),
    ("sales", "Sales", ft.Icons.POINT_OF_SALE_OUTLINED),
    ("invoices", "Invoices", ft.Icons.DESCRIPTION_OUTLINED),
    ("accounts", "Accounts", ft.Icons.ACCOUNT_BALANCE_OUTLINED),
    ("hr", "Human Resources", ft.Icons.PEOPLE_OUTLINED),
]


def _is_prod() -> bool:
    env = (os.getenv("BIZTRACK_ENV") or os.getenv("APP_ENV") or "").strip().lower()
    return env in {"prod", "production"}


def _resolve_org_id() -> int:
    raw = (os.getenv("LANDING_SHOT_ORG_ID") or "").strip()
    if raw.isdigit():
        return int(raw)
    slug = (os.getenv("LANDING_SHOT_ORG") or "").strip().lower()
    with get_session() as db:
        org = db.query(OrganizationRow).filter(
            OrganizationRow.slug == slug
        ).first()
        if org:
            return int(org.id)
        first = db.query(OrganizationRow).order_by(OrganizationRow.id).first()
        if first:
            return int(first.id)
        # Prefer workspace with the most sales activity for richer screenshots.
        try:
            import sqlite3

            db_path = "zenith.db" if os.path.isfile("zenith.db") else "biztrack.db"
            if os.path.isfile(db_path):
                con = sqlite3.connect(db_path)
                row = con.execute(
                    "SELECT organization_id FROM sales "
                    "GROUP BY organization_id ORDER BY COUNT(*) DESC LIMIT 1"
                ).fetchone()
                con.close()
                if row:
                    return int(row[0])
        except Exception:
            pass
    raise RuntimeError("No organization found in database.")


def _impersonate_org_admin(auth: AuthService, org_id: int) -> None:
    if _is_prod():
        raise RuntimeError(
            "Refusing dev impersonation in production. "
            "Set BIZTRACK_ENV=development or pass credentials."
        )
    with get_session() as db:
        members = (
            db.query(OrganizationMemberRow)
            .filter_by(organization_id=org_id, is_active=True)
            .order_by(OrganizationMemberRow.id)
            .all()
        )
        if not members:
            raise RuntimeError(f"No active members for organization {org_id}.")
        member = next((m for m in members if m.role == "admin"), members[0])
        row = db.get(UserRow, member.user_id)
        org = db.get(OrganizationRow, org_id)
        if not row or not org:
            raise RuntimeError("Could not load workspace user/org.")
        auth._organization_id = org_id  # noqa: SLF001
        auth._user = _u_from_row(row, member.role)  # noqa: SLF001
        auth._profile = _profile_from_org(org, row.id)  # noqa: SLF001
        set_tenant_org_id(org_id)


def _org_branding(org_id: int) -> dict:
    b = get_org_setting(org_id, "branding") or {}
    brand = {
        "brand_name": str(b.get("brand_name") or "").strip(),
        "legal_name": str(b.get("legal_name") or "").strip(),
        "logo_url": str(b.get("logo_url") or "").strip(),
        "contact": str(b.get("contact") or "").strip(),
        "tax_id": str(b.get("tax_id") or b.get("tin") or "").strip(),
        "invoice_address": str(b.get("invoice_address") or "").strip(),
    }
    uploaded_logo = CompanyLogoService.stored_path_for_org(org_id)
    if uploaded_logo:
        brand["logo_url"] = uploaded_logo
    elif brand.get("logo_url"):
        brand["logo_url"] = resolve_ui_logo_url(resolve_stored_path(brand["logo_url"]))
    return merge_branding(brand)


def _currency(profile) -> str:
    if not profile:
        return "TSh "
    return CURRENCY_SYMBOLS.get(profile.currency, f"{profile.currency} ")


def _frame_image(raw: bytes) -> Image.Image:
    inner = Image.open(io.BytesIO(raw)).convert("RGB")
    inner = inner.resize((INNER_W, INNER_H), Image.Resampling.LANCZOS)
    out = Image.new("RGB", (FRAME_W, FRAME_H), FRAME_BG)
    out.paste(inner, (PAD, PAD))
    return out


def _sidebar(active_key: str, brand_name: str, brand_primary: str) -> ft.Container:
    items: list[ft.Control] = []
    for key, label, icon in SIDEBAR_NAV:
        on = key == active_key
        items.append(
            ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(
                            icon,
                            color=brand_primary if on else P("muted"),
                            size=18,
                        ),
                        ft.Text(
                            label,
                            color=brand_primary if on else P("muted"),
                            size=13,
                            weight=ft.FontWeight.W_600 if on else ft.FontWeight.NORMAL,
                        ),
                    ],
                    spacing=10,
                ),
                padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                border_radius=10,
                bgcolor=P("accent") if on else "transparent",
            )
        )
    return ft.Container(
        width=232,
        bgcolor=P("surface"),
        border=ft.Border.only(right=ft.BorderSide(1, P("border"))),
        content=ft.Column(
            [
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=16, vertical=18),
                    content=ft.Column(
                        [
                            ft.Text(
                                brand_name,
                                color=P("text"),
                                size=14,
                                weight=ft.FontWeight.W_600,
                                max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text("Workspace", color=P("muted"), size=10),
                        ],
                        spacing=2,
                        tight=True,
                    ),
                ),
                ft.Divider(height=1, color=P("border")),
                ft.Column(items, spacing=2, tight=True, scroll=ft.ScrollMode.AUTO),
            ],
            spacing=0,
            expand=True,
        ),
    )


def _build_services(auth: AuthService):
    user_mgmt = UserManagementService(auth)
    logo_svc = CompanyLogoService(auth)
    limits = ExpenseLimitService(auth)
    inventory = InventoryService(auth)
    accounts = AccountsService(auth)
    sales_svc = SalesService(inventory, auth, accounts)
    expenses = ExpenseService(limits, auth)
    hr_svc = HRService(auth)
    finance = FinanceService(sales_svc, expenses, hr_svc)
    accounts.set_finance_service(finance)
    invoices = InvoiceService(auth)
    return {
        "user_mgmt": user_mgmt,
        "logo_svc": logo_svc,
        "limits": limits,
        "inventory": inventory,
        "accounts": accounts,
        "sales_svc": sales_svc,
        "expenses": expenses,
        "hr_svc": hr_svc,
        "finance": finance,
        "invoices": invoices,
    }


def _build_view(
    key: str,
    page: ft.Page,
    auth: AuthService,
    svc: dict,
    cur: str,
    biz: str,
    inv_brand: dict,
) -> ft.Control:
    noop = lambda *_a, **_k: None  # noqa: E731
    if key == "dashboard":
        return build_dashboard(
            svc["finance"],
            svc["inventory"],
            cur,
            auth=auth,
            on_navigate=noop,
            page=page,
        )
    if key == "inventory":
        return build_inventory(svc["inventory"], page, cur)
    if key == "sales":
        return build_sales(
            svc["sales_svc"],
            svc["inventory"],
            svc["user_mgmt"],
            auth,
            svc["invoices"],
            page,
            cur,
            on_navigate=noop,
        )
    if key == "invoices":
        return build_invoices(
            svc["invoices"],
            svc["inventory"],
            auth,
            page,
            currency_symbol=cur,
            business_name=biz,
            invoice_branding=inv_brand,
            logo_svc=svc["logo_svc"],
        )
    if key == "accounts":
        return build_accounts(
            svc["accounts"],
            page,
            cur,
            limit_svc=svc["limits"],
            user_svc=svc["user_mgmt"],
            auth=auth,
            inv_svc=svc["invoices"],
            hr_svc=svc["hr_svc"],
            finance_svc=svc["finance"],
        )
    if key == "hr":
        return build_hr(svc["hr_svc"], auth, page, cur)
    raise ValueError(f"Unsupported view key: {key}")


def _build_shell(
    active_key: str,
    view: ft.Control,
    brand_name: str,
    brand_primary: str,
    role: str,
) -> ft.Container:
    main = ft.ListView(
        [view],
        expand=True,
        spacing=10,
        padding=ft.Padding.all(20),
        auto_scroll=False,
    )
    return ft.Container(
        width=CAPTURE_W,
        height=CAPTURE_H,
        bgcolor=P("bg"),
        content=ft.Column(
            [
                ft.Container(
                    height=52,
                    padding=ft.Padding.symmetric(horizontal=20),
                    bgcolor=P("surface"),
                    border=ft.Border.only(bottom=ft.BorderSide(1, P("border"))),
                    content=ft.Row(
                        [
                            ft.Text(
                                SIDEBAR_NAV[[k for k, _, _ in SIDEBAR_NAV].index(active_key)][1]
                                if active_key in [k for k, _, _ in SIDEBAR_NAV]
                                else active_key.title(),
                                color=P("text"),
                                size=16,
                                weight=ft.FontWeight.W_600,
                            ),
                            ft.Container(expand=True),
                            ft.Text(
                                ROLE_LABELS.get(role, role).upper(),
                                color=brand_primary,
                                size=10,
                                weight=ft.FontWeight.BOLD,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ),
                ft.Row(
                    [
                        _sidebar(active_key, brand_name, brand_primary),
                        ft.Container(content=main, expand=True),
                    ],
                    expand=True,
                    spacing=0,
                ),
            ],
            spacing=0,
            expand=True,
        ),
    )


async def _capture_scene(
    page: ft.Page,
    filename: str,
    view_key: str,
    auth: AuthService,
    svc: dict,
) -> None:
    profile = auth.current_profile
    org_id = auth.organization_id or 0
    branding = _org_branding(org_id)
    brand_name = (
        (profile.business_name if profile else "")
        or branding.get("brand_name")
        or "Workspace"
    )
    accent = (branding.get("accent_color") or APP_BRAND_BLUE).strip()
    set_brand_primary(accent)
    sync_page_theme(page)

    cur = _currency(profile)
    biz = brand_name
    inv_brand = branding
    view = _build_view(view_key, page, auth, svc, cur, biz, inv_brand)
    shell = _build_shell(
        view_key,
        view,
        brand_name,
        accent,
        auth.current_user.role if auth.current_user else "admin",
    )
    shot = ft.Screenshot(content=shell, expand=True)
    page.controls.clear()
    page.add(shot)
    page.update()
    await asyncio.sleep(0.6)
    raw = await shot.capture(pixel_ratio=1.5, delay=300)
    framed = _frame_image(raw)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, filename)
    framed.save(path, "PNG", optimize=True)
    print("wrote", path)


async def _run(page: ft.Page) -> None:
    page.title = "Landing screenshot capture"
    page.padding = 0
    page.bgcolor = P("bg")
    try:
        page.window.width = CAPTURE_W
        page.window.height = CAPTURE_H
    except Exception:
        pass

    set_mode("light")
    sync_page_theme(page)
    init_db()

    auth = AuthService()
    email = (os.getenv("LANDING_SHOT_EMAIL") or "").strip()
    password = os.getenv("LANDING_SHOT_PASSWORD") or ""
    org_id = _resolve_org_id()

    if email and password:
        auth.login(email, password)
        if auth.organization_id != org_id:
            auth.switch_organization(org_id)
    else:
        _impersonate_org_admin(auth, org_id)

    if not auth.current_user or not auth.organization_id:
        raise RuntimeError("Could not establish workspace session for capture.")

    svc = _build_services(auth)
    print(
        f"Capturing as {auth.current_user.full_name} "
        f"@ org {auth.organization_id} ({auth.current_profile.business_name if auth.current_profile else '?'})"
    )

    for filename, view_key in SCENES.items():
        await _capture_scene(page, filename, view_key, auth, svc)

    print(f"Done — {len(SCENES)} images in {OUT}")
    await page.window.close()


def main(page: ft.Page) -> None:
    page.run_task(_run, page)


if __name__ == "__main__":
    ft.run(main, view=ft.AppView.FLET_APP_HIDDEN, assets_dir="assets")
