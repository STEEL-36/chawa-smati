import flet as ft
import hashlib
import os
import json
import unicodedata
import shutil
from html import escape as html_escape
from io import BytesIO
from datetime import datetime, date, timedelta
from urllib.parse import quote
import urllib.request
from ui.theme import (
    PRIMARY, GREEN, RED, AMBER, BLUE, WHITE, P,
    field, btn_primary, btn_outline, btn_ghost,
    divider, section_title, tab_btn, page_header,
    status_badge, info_row, card, panel,
    themed_dropdown,
)
from services.services import (
    AuthService, UserManagementService,
    CompanyLogoService, ClaimRoutingService,
    ExpenseLimitService, InventoryService, SalesService, HRService,
)
from services.reporting import (
    ReportingService,
    analytics_rows_to_csv_bytes,
    analytics_run_to_json_bytes,
    build_export_file_name,
    build_report_metadata,
    canonical_report_row,
)
from models.models import ROLES, ROLE_LABELS, EXPENSE_CATEGORIES, TIMEZONES
from utils.org_settings import get_org_setting, set_org_setting
from utils.app_branding import APP_NAME, APP_BRAND_BLUE
from utils.upload_quota import quota_summary
from ui.flet_files import launch_html_print_window, pick_needs_file_bytes, save_file_needs_src_bytes
from ui.timezone_utils import format_datetime_for_auth, format_now, timezone_label
from database.db import (
    get_session,
    SaleRow,
    ExpenseRow,
    InvoiceRow,
    ProductRow,
    StaffDocumentRow,
    DiscountRequestRow,
    InventoryTransferRow,
    ExpenseClaimRow,
    LeaveRequestRow,
)


def build_settings(auth: AuthService,
                   user_svc: UserManagementService,
                   logo_svc: CompanyLogoService,
                   routing_svc: ClaimRoutingService,
                   limit_svc: ExpenseLimitService,
                   page: ft.Page,
                   accounts_svc=None,
                   initial_tab: str | None = None,
                   report_only: bool = False,
                   show_header: bool = True,
                   header_title: str = "Admin Portal",
                   header_subtitle: str = "Manage your workspace and admin controls") -> ft.Column:
    active_tab = [initial_tab or ("reports" if report_only else "profile")]
    # Single scroll owner: outer app ListView handles vertical scrolling.
    # Nested scrollable columns can produce phantom gray render regions in web mode.
    content    = ft.Column(
        spacing=10,
        tight=True,
        expand=False,
        horizontal_alignment=ft.CrossAxisAlignment.START,
    )
    tabs_row   = ft.Row(spacing=0, wrap=True)
    err_t      = ft.Text("", color=RED,   size=12)
    ok_t       = ft.Text("", color=GREEN, size=12)
    profile    = auth.current_profile
    current_user = auth.current_user
    biz_type = (getattr(profile, "business_type", "") or "").strip().lower() if profile else ""
    is_restaurant = biz_type in ("restaurant / food", "restaurant", "food", "food service")
    is_admin = bool(current_user and current_user.role == "admin")
    inv_svc = InventoryService(auth)
    sales_svc = SalesService(inv_svc, auth)
    hr_svc = HRService(auth)
    reporting_svc = ReportingService(auth)

    def _restaurant_store_path() -> str:
        os.makedirs("uploads", exist_ok=True)
        return os.path.join("uploads", f"restaurant_ops_org_{auth.organization_id or 0}.json")

    def _load_restaurant_store() -> dict:
        path = _restaurant_store_path()
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f) or {}
        except Exception:
            return {}

    def _save_restaurant_store(data: dict) -> None:
        with open(_restaurant_store_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _branding_store_path() -> str:
        os.makedirs("uploads", exist_ok=True)
        return os.path.join("uploads", f"branding_org_{auth.organization_id or 0}.json")

    def _load_branding_store() -> dict:
        oid = auth.organization_id or 0
        branding = get_org_setting(oid, "branding") if oid else {}
        if branding:
            return {"branding": branding}
        path = _branding_store_path()
        if not os.path.exists(path):
            legacy = _load_restaurant_store().get("branding", {}) if is_restaurant else {}
            return {"branding": legacy or {}}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            if not isinstance(data, dict):
                data = {}
            data.setdefault("branding", {})
            return data
        except Exception:
            return {"branding": {}}

    def _save_branding_store(data: dict) -> None:
        oid = auth.organization_id or 0
        branding = (data or {}).get("branding") or {}
        if oid:
            set_org_setting(oid, "branding", branding)
        with open(_branding_store_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _patch_branding(**fields) -> dict:
        """Merge branding fields without wiping keys managed in other tabs."""
        store = _load_branding_store()
        branding = dict(store.get("branding") or {})
        for key, value in fields.items():
            branding[key] = value
        store["branding"] = branding
        _save_branding_store(store)
        return branding

    TABS = [
        ("profile",   "Workspace Profile"),
        ("logo",      "Company Logo"),
        ("users",     "User Management"),
        ("limits",    "Expense Limits"),
        ("routing",   "Claim Routing"),
        ("security",  "Security"),
    ]
    if is_admin:
        TABS.insert(2, ("business", "Business Details"))
        TABS.insert(3, ("branding", "Branding Studio"))

    def build_tabs():
        tabs_row.controls.clear()
        for key, label in TABS:
            tabs_row.controls.append(
                tab_btn(label, active_tab[0] == key,
                        lambda e, k=key: switch(k)))

    def switch(k):
        active_tab[0] = k
        build_tabs(); load(); page.update()

    # ── Workspace Profile ─────────────────────────────────────────────────────
    def show_profile():
        content.controls.clear()
        profile = auth.current_profile
        f_bname = field("Workspace Name",
                        profile.business_name if profile else "")
        type_dd = themed_dropdown(
            label="Workspace Type",
            value=profile.business_type if profile else None,
            options=[ft.DropdownOption(t) for t in [
                "Retail","Wholesale","Restaurant / Food",
                "Services","Manufacturing","Freelance","Other"]],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=True,
        )
        cur_dd = themed_dropdown(
            label="Currency",
            value=profile.currency if profile else None,
            options=[ft.DropdownOption(c) for c in [
                "USD","TZS","KES","UGX","ZAR",
                "NGN","GHS","EUR","GBP","INR"]],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=True,
        )
        tz_dd = themed_dropdown(
            label="Timezone",
            value=getattr(profile, "timezone", "UTC") if profile else "UTC",
            options=[ft.DropdownOption(tz) for tz in TIMEZONES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"),
            border_color=P("border"),
            focused_border_color=PRIMARY,
            border_radius=10,
            expand=True,
        )
        f_vat = field("Default VAT %",
                      str(profile.vat_percent) if profile else "16",
                      keyboard=ft.KeyboardType.NUMBER,
                      expand=False, width=130)
        f_due_days = field(
            "Invoice Due Days",
            str(getattr(profile, "default_invoice_due_days", 30) if profile else 30),
            keyboard=ft.KeyboardType.NUMBER,
            expand=False,
            width=150,
        )

        def save(_):
            err_t.value = ok_t.value = ""
            try:
                auth.save_profile(
                    f_bname.value or "",
                    type_dd.value or "Other",
                    cur_dd.value or "USD",
                    float(f_vat.value or 16),
                    int(float(f_due_days.value or 30)),
                    tz_dd.value or "UTC",
                )
                ok_t.value = "✓ Profile saved successfully."
                page.update()
            except Exception as e:
                err_t.value = str(e); page.update()

        user = auth.current_user
        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Workspace Details", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    divider(),
                    ft.Row([
                        ft.Container(
                            content=ft.Column([
                                info_row("Owner", user.full_name),
                                info_row("Email", user.email),
                                info_row("Role", ROLE_LABELS.get(
                                    user.role, user.role)),
                                info_row("Timezone", getattr(profile, "timezone", "UTC") if profile else "UTC"),
                                info_row("Member since",
                                         user.created_at.strftime(
                                             "%B %d, %Y")),
                            ], spacing=8),
                            bgcolor=P("accent"),
                            border_radius=12,
                            padding=ft.Padding.all(16),
                            expand=True,
                        ),
                        ft.Container(
                            content=ft.Column([
                                ft.Text("Edit Profile", color=P("text"),
                                        size=13, weight=ft.FontWeight.W_600),
                                f_bname,
                                ft.Row([type_dd, cur_dd], spacing=10),
                                tz_dd,
                                ft.Row([f_vat, f_due_days], spacing=10),
                                ft.Row([
                                    btn_primary("Save Changes",
                                                icon=ft.Icons.SAVE_OUTLINED,
                                                on_click=save,
                                                color=PRIMARY),
                                    err_t, ok_t,
                                ], spacing=10),
                            ], spacing=10),
                            expand=True,
                        ),
                    ], spacing=16,
                       vertical_alignment=ft.CrossAxisAlignment.START),
                ], spacing=12),
                padding=20,
            ),
        ]

    # ── Company Logo ──────────────────────────────────────────────────────────
    def show_logo():
        content.controls.clear()
        user     = auth.current_user
        logo     = logo_svc.get_logo()
        file_t   = ft.Text(
            f"Current: {logo.file_name}" if logo else "No logo uploaded.",
            color=P("muted"), size=12)
        preview  = ft.Container(
            width=160, height=160,
            bgcolor=P("accent"),
            border_radius=12,
            border=ft.Border.all(2, P("border")),
            content=ft.Column([
                ft.Icon(ft.Icons.BUSINESS_OUTLINED,
                        color=P("muted"), size=48),
                ft.Text("Logo Preview", color=P("muted"), size=11),
            ], alignment=ft.MainAxisAlignment.CENTER,
               horizontal_alignment=ft.CrossAxisAlignment.CENTER,
               spacing=6),
            alignment=ft.Alignment(0, 0),
        )

        if logo and os.path.exists(logo.stored_path):
            preview.content = ft.Image(
                src=logo.stored_path,
                width=160, height=160,
                fit="contain")

        async def _do_pick():
            # Ephemeral FilePicker (Flet 0.24+): do not use FilePickerResultEvent / on_result.
            use_data = pick_needs_file_bytes(page)
            files = await ft.FilePicker().pick_files(
                allow_multiple=False,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["png","jpg","jpeg","svg","webp"],
                with_data=use_data,
            )
            if not files:
                return
            sel = files[0]
            try:
                if use_data:
                    if not sel.bytes:
                        file_t.value = "Could not read logo file."
                        file_t.color = RED
                        page.update()
                        return
                    saved = logo_svc.save_logo_from_bytes(sel.bytes, sel.name)
                else:
                    if not sel.path or not os.path.isfile(sel.path):
                        file_t.value = "Could not access that file."
                        file_t.color = RED
                        page.update()
                        return
                    saved = logo_svc.save_logo(sel.path)
                file_t.value = f"✓ Logo saved: {saved.file_name}"
                file_t.color = GREEN
                preview.content = ft.Image(
                    src=saved.stored_path,
                    width=160, height=160,
                    fit="contain")
                page.update()
            except Exception as e:
                file_t.value = str(e)
                file_t.color = RED
                page.update()

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Company Logo", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Upload your company logo. "
                        "It will appear on invoices and documents.",
                        color=P("muted"), size=12),
                    ft.Text(
                        (
                            f"Storage: {quota_summary(getattr(auth, 'organization_id', None))['used_label']} "
                            f"of {quota_summary(getattr(auth, 'organization_id', None))['quota_label']} used"
                        ),
                        color=P("muted"),
                        size=11,
                    ),
                    divider(),
                    ft.Row([
                        preview,
                        ft.Column([
                            file_t,
                            ft.Text(
                                "Supported: PNG, JPG, JPEG, SVG, WebP\n"
                                "Recommended: 512×512px or larger",
                                color=P("muted"), size=11),
                            ft.Button(
                                "Choose Logo File",
                                icon=ft.Icons.UPLOAD_FILE_OUTLINED,
                                on_click=lambda _: page.run_task(_do_pick),
                                style=ft.ButtonStyle(
                                    bgcolor=PRIMARY, color=WHITE,
                                    shape=ft.RoundedRectangleBorder(
                                        radius=12),
                                    elevation=0,
                                ),
                            ),
                        ], spacing=10, expand=True),
                    ], spacing=20,
                       vertical_alignment=ft.CrossAxisAlignment.START),
                ], spacing=14),
                padding=20,
            ),
        ]

    # ── Business Details (invoices & documents) ─────────────────────────────
    def show_business():
        content.controls.clear()
        profile = auth.current_profile
        store = _load_branding_store()
        branding = store.get("branding", {}) or {}

        f_legal = field(
            "Legal / registered business name",
            branding.get("legal_name") or (profile.business_name if profile else ""),
            expand=False,
            width=320,
        )
        f_phone = field(
            "Phone number",
            branding.get("contact") or "",
            expand=False,
            width=220,
            keyboard=ft.KeyboardType.PHONE,
        )
        f_tin = field(
            "TIN / Tax ID",
            branding.get("tax_id") or "",
            expand=False,
            width=220,
        )
        f_email = field(
            "Business email (on invoices)",
            branding.get("support_email") or "",
            expand=False,
            width=320,
            keyboard=ft.KeyboardType.EMAIL,
        )
        f_address = ft.TextField(
            label="Business address",
            value=branding.get("invoice_address") or "",
            hint_text="Street, city, region, country — printed on invoices & PDFs",
            color=P("text"),
            bgcolor=P("surface"),
            border_color=P("border"),
            focused_border_color=PRIMARY,
            border_radius=10,
            multiline=True,
            min_lines=3,
            max_lines=5,
            height=96,
            width=480,
            expand=False,
        )
        f_bank = ft.TextField(
            label="Payment / bank details (optional)",
            value=branding.get("footer_text") or "",
            hint_text="Bank name, account number, mobile money — shown at bottom of invoices",
            color=P("text"),
            bgcolor=P("surface"),
            border_color=P("border"),
            focused_border_color=PRIMARY,
            border_radius=10,
            multiline=True,
            min_lines=2,
            max_lines=4,
            height=72,
            width=480,
            expand=False,
        )

        def save_business(_):
            err_t.value = ok_t.value = ""
            if not is_admin:
                err_t.value = "Only admin can change business details."
                page.update()
                return
            try:
                _patch_branding(
                    legal_name=(f_legal.value or "").strip(),
                    contact=(f_phone.value or "").strip(),
                    tax_id=(f_tin.value or "").strip(),
                    support_email=(f_email.value or "").strip(),
                    invoice_address=(f_address.value or "").strip(),
                    footer_text=(f_bank.value or "").strip(),
                )
                if is_restaurant:
                    try:
                        legacy_store = _load_restaurant_store()
                        legacy_store["branding"] = dict(_load_branding_store().get("branding") or {})
                        _save_restaurant_store(legacy_store)
                    except Exception:
                        pass
                ok_t.value = "✓ Business details saved — they will appear on new invoice PDFs."
                page.update()
            except Exception as e:
                err_t.value = str(e)
                page.update()

        missing = []
        if not (f_address.value or "").strip():
            missing.append("address")
        if not (f_phone.value or "").strip():
            missing.append("phone")
        if not (f_tin.value or "").strip():
            missing.append("TIN")
        hint = (
            ft.Text(
                f"Missing on invoices: {', '.join(missing)}. Fill these in for professional documents.",
                color=AMBER,
                size=12,
            )
            if missing
            else ft.Text(
                "These details print on invoice PDFs and other business documents.",
                color=P("muted"),
                size=12,
            )
        )

        content.controls += [
            ft.Container(
                expand=False,
                content=panel(
                    ft.Column([
                        ft.Text("Business Details", color=P("text"), size=15,
                                weight=ft.FontWeight.W_600),
                        ft.Text(
                            "Official company information for invoices, receipts, and exports.",
                            color=P("muted"), size=12,
                        ),
                        divider(),
                        hint,
                        f_legal,
                        f_address,
                        ft.Row(
                            [f_phone, f_tin],
                            spacing=12,
                            wrap=False,
                            scroll=ft.ScrollMode.AUTO,
                        ),
                        f_email,
                        f_bank,
                        ft.Row([
                            btn_primary(
                                "Save Business Details",
                                icon=ft.Icons.SAVE_OUTLINED,
                                on_click=save_business,
                                color=PRIMARY,
                            ),
                            err_t,
                            ok_t,
                        ], spacing=10, wrap=False),
                    ], spacing=12, tight=True, expand=False),
                    padding=20,
                    expand=False,
                ),
            ),
        ]

    # ── Global Branding Studio (Admin only) ──────────────────────────────────
    def show_branding():
        content.controls.clear()
        store = _load_branding_store()
        branding = store.get("branding", {}) or {}
        preview_col = ft.Column(spacing=10)
        preview_wrap = ft.Container(
            content=preview_col,
            bgcolor="#09090B" if getattr(page, "theme_mode", "light") == "dark" else "#F8FAFC",
            border=ft.Border.all(1, P("border")),
            border_radius=12,
            padding=ft.Padding.all(12),
        )
        logo_status_t = ft.Text("No logo selected.", color=P("muted"), size=11)
        health_t = ft.Text("", color=AMBER, size=11)
        preview_dark = [getattr(page, "theme_mode", "dark") == "dark"]

        presets = {
            "Retail - Premium Commerce": {"industry": "retail", "accent": APP_BRAND_BLUE, "secondary": "#F16E22", "tagline": "Delight customers at every touchpoint."},
            "Services - Trust & Clarity": {"industry": "services", "accent": "#0EA5E9", "secondary": "#22C55E", "tagline": "Trusted service, measurable outcomes."},
            "Manufacturing - Industrial Pro": {"industry": "manufacturing", "accent": "#1D4ED8", "secondary": "#F59E0B", "tagline": "Precision operations. Predictable delivery."},
            "Restaurant - Hospitality Modern": {"industry": "restaurant", "accent": "#DC2626", "secondary": "#F59E0B", "tagline": "Great food. Fast flow. Happy guests."},
            "Healthcare - Clean Care": {"industry": "healthcare", "accent": "#0F766E", "secondary": "#2563EB", "tagline": "Care quality with operational confidence."},
        }

        f_brand = field("Brand Name", branding.get("brand_name") or (profile.business_name if profile else APP_NAME), expand=False, width=260)
        f_legal = field("Legal/Invoice Entity", branding.get("legal_name") or "", expand=True)
        f_invoice_addr = ft.TextField(
            label="Business Address (on invoices)",
            value=branding.get("invoice_address") or "",
            hint_text="Street, city, country — shown on PDF invoices",
            color=P("text"),
            bgcolor=P("accent"),
            border_color=P("border"),
            focused_border_color=P("primary"),
            border_radius=10,
            multiline=True,
            min_lines=2,
            max_lines=4,
            expand=True,
        )
        f_tagline = field("Brand Tagline", branding.get("tagline") or "", expand=True)
        f_logo = field("Logo URL", branding.get("logo_url") or "", expand=True)
        f_favicon = field("Favicon URL", branding.get("favicon_url") or "", expand=True)
        f_contact = field("Support Phone / Contact", branding.get("contact") or "", expand=True)
        f_support_email = field("Support Email", branding.get("support_email") or "", expand=True)
        f_domain = field("Primary Domain", branding.get("website_domain") or "", expand=True)
        f_footer = field("Payment Notes / Bank Details (on invoices)", branding.get("footer_text") or "", expand=True)
        f_accent = field("Primary Color", branding.get("accent_color") or APP_BRAND_BLUE, expand=False, width=150)
        f_secondary = field("Secondary Color", branding.get("secondary_color") or "#2563EB", expand=False, width=150)
        industry_dd = themed_dropdown(
            label="Industry Profile",
            value=branding.get("industry") or "other",
            options=[ft.DropdownOption(x) for x in ["retail", "services", "manufacturing", "restaurant", "healthcare", "other"]],
            expand=False,
            width=170,
        )
        preset_dd = themed_dropdown(
            label="Preset",
            options=[ft.DropdownOption(p) for p in presets.keys()],
            expand=False,
            width=260,
        )
        preview_mode_sw = ft.Switch(value=preview_dark[0], active_color=P("primary"))

        def _norm_hex(c: str, fallback: str) -> str:
            v = (c or "").strip() or fallback
            if not v.startswith("#"):
                v = f"#{v}"
            if len(v) == 4:
                v = "#" + "".join(ch * 2 for ch in v[1:])
            return v if len(v) == 7 else fallback

        def _contrast_ratio(bg_hex: str, fg_hex: str = "#FFFFFF") -> float:
            def _lum(h: str) -> float:
                r = int(h[1:3], 16) / 255.0
                g = int(h[3:5], 16) / 255.0
                b = int(h[5:7], 16) / 255.0
                def lin(v: float) -> float:
                    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
                return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
            try:
                l1 = _lum(bg_hex)
                l2 = _lum(fg_hex)
                return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)
            except Exception:
                return 0.0

        def _brand_score() -> tuple[int, int]:
            checks = [
                (f_brand.value or "").strip(),
                (f_tagline.value or "").strip(),
                (f_logo.value or "").strip(),
                (f_accent.value or "").strip(),
                (f_secondary.value or "").strip(),
                (f_support_email.value or "").strip(),
                (f_domain.value or "").strip(),
                (f_footer.value or "").strip(),
            ]
            done = sum(1 for x in checks if x)
            return done, len(checks)

        def render_preview():
            primary = _norm_hex(f_accent.value or "", APP_BRAND_BLUE)
            secondary = _norm_hex(f_secondary.value or "", "#2563EB")
            p_bg = "#09090B" if preview_dark[0] else "#F8FAFC"
            p_surface = "#171A25" if preview_dark[0] else "#FFFFFF"
            p_text = "#EFF4FF" if preview_dark[0] else "#0F172A"
            p_muted = "#93A0BD" if preview_dark[0] else "#475569"
            p_border = "#364059" if preview_dark[0] else "#E2E8F0"
            preview_wrap.bgcolor = p_bg
            c1 = _contrast_ratio(primary)
            c2 = _contrast_ratio(secondary)
            done, total = _brand_score()
            health_t.value = f"Brand completeness: {done}/{total}  •  Primary contrast: {c1:.2f}  •  Secondary contrast: {c2:.2f}"
            health_t.color = GREEN if (done >= 6 and c1 >= 4.5 and c2 >= 3.0) else AMBER

            brand_name = (f_brand.value or "Brand Name").strip()
            tag = (f_tagline.value or "Brand promise").strip()
            support = (f_support_email.value or f_contact.value or "support@brand.com").strip()
            footer = (f_footer.value or "All rights reserved.").strip()

            preview_col.controls = [
                ft.Text("Live Multi-Surface Preview", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                ft.ResponsiveRow(
                    [
                        ft.Container(
                            col={"sm": 12, "md": 6},
                            bgcolor=p_surface,
                            border=ft.Border.all(1, p_border),
                            border_radius=10,
                            padding=ft.Padding.all(10),
                            content=ft.Column([
                                ft.Text("App Shell", color=p_muted, size=10),
                                ft.Row([
                                    ft.Container(width=24, height=24, border_radius=6, bgcolor=primary),
                                    ft.Text(brand_name, color=p_text, size=13, weight=ft.FontWeight.BOLD, expand=True),
                                    ft.Container(content=ft.Text("Admin", color=WHITE, size=9), bgcolor=secondary, border_radius=10, padding=ft.Padding.symmetric(horizontal=8, vertical=3)),
                                ], spacing=8),
                            ], spacing=8),
                        ),
                        ft.Container(
                            col={"sm": 12, "md": 6},
                            bgcolor=p_surface,
                            border=ft.Border.all(1, p_border),
                            border_radius=10,
                            padding=ft.Padding.all(10),
                            content=ft.Column([
                                ft.Text("Landing Hero", color=p_muted, size=10),
                                ft.Text(brand_name, color=p_text, size=14, weight=ft.FontWeight.BOLD),
                                ft.Text(tag, color=p_muted, size=11),
                                ft.Row([
                                    ft.Container(content=ft.Text("Get Started", color=WHITE, size=10, weight=ft.FontWeight.BOLD), bgcolor=primary, border_radius=8, padding=ft.Padding.symmetric(horizontal=10, vertical=6)),
                                    ft.Container(content=ft.Text("Talk to Sales", color=WHITE, size=10, weight=ft.FontWeight.BOLD), bgcolor=secondary, border_radius=8, padding=ft.Padding.symmetric(horizontal=10, vertical=6)),
                                ], spacing=6),
                            ], spacing=6),
                        ),
                        ft.Container(
                            col={"sm": 12, "md": 6},
                            bgcolor=p_surface,
                            border=ft.Border.all(1, p_border),
                            border_radius=10,
                            padding=ft.Padding.all(10),
                            content=ft.Column([
                                ft.Text("Invoice Header", color=p_muted, size=10),
                                ft.Container(height=4, bgcolor=primary, border_radius=4),
                                ft.Text(f"{brand_name} • Invoice #INV-1001", color=p_text, size=12, weight=ft.FontWeight.W_600),
                                ft.Text(footer, color=p_muted, size=10),
                            ], spacing=6),
                        ),
                        ft.Container(
                            col={"sm": 12, "md": 6},
                            bgcolor=p_surface,
                            border=ft.Border.all(1, p_border),
                            border_radius=10,
                            padding=ft.Padding.all(10),
                            content=ft.Column([
                                ft.Text("Support & Domain", color=p_muted, size=10),
                                ft.Text(f"Domain: {(f_domain.value or 'app.brand.com').strip()}", color=p_text, size=11),
                                ft.Text(f"Support: {support}", color=p_muted, size=10),
                            ], spacing=4),
                        ),
                    ],
                    spacing=8,
                    run_spacing=8,
                ),
            ]

        def save_branding(_):
            err_t.value = ok_t.value = ""
            if not is_admin:
                err_t.value = "Only admin can change branding."
                page.update()
                return
            primary = _norm_hex(f_accent.value or "", APP_BRAND_BLUE)
            secondary = _norm_hex(f_secondary.value or "", "#2563EB")
            existing = dict(store.get("branding") or {})
            store["branding"] = {
                **existing,
                "industry": (industry_dd.value or "other").strip(),
                "brand_name": (f_brand.value or "").strip() or (profile.business_name if profile else APP_NAME),
                "legal_name": (f_legal.value or "").strip(),
                "accent_color": primary,
                "secondary_color": secondary,
                "tagline": (f_tagline.value or "").strip(),
                "logo_url": (f_logo.value or "").strip(),
                "favicon_url": (f_favicon.value or "").strip(),
                "contact": (f_contact.value or "").strip(),
                "support_email": (f_support_email.value or "").strip(),
                "invoice_address": (f_invoice_addr.value or "").strip(),
                "website_domain": (f_domain.value or "").strip(),
                "footer_text": (f_footer.value or "").strip(),
            }
            _save_branding_store(store)
            if is_restaurant:
                try:
                    legacy_store = _load_restaurant_store()
                    legacy_store["branding"] = dict(store["branding"])
                    _save_restaurant_store(legacy_store)
                except Exception:
                    pass
            ok_t.value = "✓ Enterprise brand pack saved."
            render_preview()
            page.update()

        def reset_defaults(_):
            f_brand.value = profile.business_name if profile else APP_NAME
            f_legal.value = ""
            f_accent.value = APP_BRAND_BLUE
            f_secondary.value = "#2563EB"
            f_tagline.value = ""
            f_logo.value = ""
            f_favicon.value = ""
            f_contact.value = ""
            f_support_email.value = ""
            f_domain.value = ""
            f_footer.value = ""
            industry_dd.value = "other"
            preset_dd.value = None
            logo_status_t.value = "Brand assets reset."
            logo_status_t.color = P("muted")
            render_preview()
            page.update()

        def apply_preset(_):
            p = presets.get(preset_dd.value or "")
            if not p:
                return
            industry_dd.value = p["industry"]
            f_accent.value = p["accent"]
            f_secondary.value = p["secondary"]
            if not (f_tagline.value or "").strip():
                f_tagline.value = p["tagline"]
            render_preview()
            page.update()

        async def _pick_brand_logo():
            use_data = pick_needs_file_bytes(page)
            files = await ft.FilePicker().pick_files(
                allow_multiple=False,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["png", "jpg", "jpeg", "webp", "svg"],
                with_data=use_data,
            )
            if not files:
                return
            sel = files[0]
            try:
                d = os.path.join("uploads", f"branding_org_{auth.organization_id or 0}")
                os.makedirs(d, exist_ok=True)
                if use_data:
                    if not sel.bytes:
                        logo_status_t.value = "Could not read logo file."
                        logo_status_t.color = RED
                        page.update()
                        return
                    ext = os.path.splitext(sel.name)[1].lower() or ".png"
                    out = os.path.join(d, f"brand_logo{ext}")
                    with open(out, "wb") as fh:
                        fh.write(sel.bytes)
                else:
                    if not sel.path or not os.path.isfile(sel.path):
                        logo_status_t.value = "Could not access that file."
                        logo_status_t.color = RED
                        page.update()
                        return
                    ext = os.path.splitext(sel.path)[1].lower() or ".png"
                    out = os.path.join(d, f"brand_logo{ext}")
                    shutil.copy2(sel.path, out)
                f_logo.value = out
                logo_status_t.value = f"✓ Logo uploaded: {os.path.basename(out)}"
                logo_status_t.color = GREEN
                render_preview()
                page.update()
            except Exception as e:
                logo_status_t.value = str(e)
                logo_status_t.color = RED
                page.update()

        f_brand.on_change = lambda _: render_preview()
        f_tagline.on_change = lambda _: render_preview()
        f_logo.on_change = lambda _: render_preview()
        f_contact.on_change = lambda _: render_preview()
        f_support_email.on_change = lambda _: render_preview()
        f_domain.on_change = lambda _: render_preview()
        f_footer.on_change = lambda _: render_preview()
        f_accent.on_change = lambda _: render_preview()
        f_secondary.on_change = lambda _: render_preview()
        preset_dd.on_select = apply_preset
        preview_mode_sw.on_change = lambda e: (preview_dark.__setitem__(0, bool(e.control.value)), render_preview(), page.update())
        render_preview()

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Branding Studio", color=P("text"), size=15, weight=ft.FontWeight.W_600),
                    ft.Text("Enterprise-grade white-label studio inspired by modern SaaS design systems: tokenized colors, industry presets, multi-surface previews, and accessibility health checks.", color=P("muted"), size=12),
                    divider(),
                    ft.Row([industry_dd, preset_dd, ft.Text("Dark preview", color=P("muted"), size=11), preview_mode_sw], spacing=10),
                    ft.Text("Identity", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                    ft.Row([f_brand, f_legal], spacing=10),
                    f_invoice_addr,
                    f_tagline,
                    ft.Text("Brand Tokens", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                    ft.Row([f_accent, f_secondary], spacing=10),
                    ft.Text("Assets & Channels", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                    ft.Row(
                        [
                            f_logo,
                            ft.Button(
                                "Upload Logo",
                                icon=ft.Icons.UPLOAD_FILE_OUTLINED,
                                on_click=lambda _: page.run_task(_pick_brand_logo),
                                style=ft.ButtonStyle(
                                    bgcolor=PRIMARY, color=WHITE,
                                    shape=ft.RoundedRectangleBorder(radius=12),
                                    elevation=0,
                                ),
                            ),
                        ],
                        spacing=10,
                    ),
                    f_favicon,
                    logo_status_t,
                    ft.Row([f_domain, f_support_email], spacing=10),
                    f_contact,
                    f_footer,
                    preview_wrap,
                    health_t,
                    ft.Row([
                        btn_primary("Save Brand Pack", icon=ft.Icons.AUTO_AWESOME_OUTLINED, on_click=save_branding, color=PRIMARY),
                        btn_outline("Reset", on_click=reset_defaults, color=P("muted")),
                        err_t, ok_t,
                    ], spacing=10),
                ], spacing=12),
                padding=18,
            ),
        ]

    # ── User Management ───────────────────────────────────────────────────────
    def show_users():
        content.controls.clear()
        f_name  = field("Full Name",    "Jane Doe")
        f_email = field("Email Address","jane@company.com",
                        keyboard=ft.KeyboardType.EMAIL)
        f_pass  = field("Password",     "Min. 8 chars",
                        password=True)
        role_dd = themed_dropdown(
            label="Role",
            options=[ft.DropdownOption(key=r, text=ROLE_LABELS[r])
                     for r in ROLES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=200,
        )

        def create(_):
            err_t.value = ok_t.value = ""
            name  = f_name.value or ""
            email = f_email.value or ""
            pw    = f_pass.value or ""
            role  = role_dd.value
            if not name or not email or not pw or not role:
                err_t.value = "All fields required."
                page.update(); return
            try:
                u = user_svc.create_user(name, email, pw, role)
                ok_t.value = (f"✓ {u.full_name} created as "
                               f"{ROLE_LABELS[role]}.")
                f_name.value = f_email.value = f_pass.value = ""
                role_dd.value = None
                show_users(); page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        users    = user_svc.get_all_users()
        list_col = ft.Column(spacing=6)

        # Summary chips
        role_counts = {}
        for u in users:
            role_counts[u.role] = role_counts.get(u.role, 0) + 1

        list_col.controls.append(ft.Row([
            ft.Container(
                content=ft.Column([
                    ft.Text(str(count), color=WHITE, size=18,
                            weight=ft.FontWeight.BOLD),
                    ft.Text(ROLE_LABELS.get(role, role),
                            color=WHITE, size=10),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                   spacing=2),
                bgcolor=PRIMARY, border_radius=12,
                padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                width=110,
            )
            for role, count in role_counts.items()
        ], spacing=8, wrap=True))

        list_col.controls.append(ft.Container(height=8))

        # Table header
        list_col.controls.append(ft.Container(
            content=ft.Row([
                ft.Text("Name",   color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=3),
                ft.Text("Email",  color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=4),
                ft.Text("Role",   color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=2),
                ft.Text("Status", color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=1),
                ft.Text("",       color=P("muted"), size=11,
                        expand=2),
            ], spacing=8),
            bgcolor=P("accent"), border_radius=8,
            padding=ft.Padding.symmetric(horizontal=14, vertical=8)))

        for u in users:
            role_dd_u = themed_dropdown(
                value=u.role,
                options=[ft.DropdownOption(key=r, text=ROLE_LABELS[r])
                         for r in ROLES],
                color=P("input_text"),
                label_style=ft.TextStyle(color=P("label")),
                bgcolor=P("accent"), border_color=P("border"),
                focused_border_color=PRIMARY,
                border_radius=8, expand=True,
                on_select=lambda e, uid=u.id: (
                    user_svc.update_role(uid, e.control.value),
                    ok_t.__setattr__("value", "✓ Role updated."),
                    page.update()),
            )

            def toggle_fn(uid, is_active):
                def fn(_):
                    user_svc.toggle_active(uid)
                    ok_t.value = ("✓ User disabled."
                                   if is_active else "✓ User enabled.")
                    ok_t.color = RED if is_active else GREEN
                    show_users(); page.update()
                return fn

            row_panel = panel(
                ft.Row([
                    ft.Column([
                        ft.Text(u.full_name, color=P("text"),
                                size=13, weight=ft.FontWeight.W_500),
                        ft.Text(u.created_at.strftime("%b %d, %Y"),
                                color=P("muted"), size=10),
                    ], expand=3, spacing=1),
                    ft.Text(u.email, color=P("muted"),
                            size=12, expand=4),
                    ft.Container(content=role_dd_u, expand=2),
                    ft.Container(
                        content=status_badge(
                            "active" if u.is_active else "inactive"),
                        expand=1,
                    ),
                    ft.Row([
                        ft.IconButton(
                                icon=ft.Icons.TOGGLE_ON
                                if u.is_active
                                else ft.Icons.TOGGLE_OFF,
                                icon_color=GREEN if u.is_active
                                else RED,
                                icon_size=22,
                            on_click=toggle_fn(u.id, u.is_active),
                            tooltip=(
                                "Disable user"
                                if u.is_active
                                else "Enable user"
                            ),
                        ),
                    ], expand=2),
                ], spacing=8),
                padding=10,
                radius=10,
            )
            row_panel.padding = ft.Padding.symmetric(horizontal=14, vertical=10)
            list_col.controls.append(row_panel)

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Create New User", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    ft.Row([f_name, f_email, f_pass, role_dd],
                           spacing=10),
                    ft.Row([
                        btn_primary("Create User",
                                     icon=ft.Icons.PERSON_ADD_OUTLINED,
                                     on_click=create, color=PRIMARY),
                        err_t, ok_t,
                    ], spacing=10),
                ], spacing=12),
                padding=18,
            ),
            divider(),
            ft.Row([
                ft.Text(f"{len(users)} Users",
                        color=P("text"), size=14,
                        weight=ft.FontWeight.W_600),
            ]),
            list_col,
        ]

    # ── Expense Limits ────────────────────────────────────────────────────────
    def show_limits():
        content.controls.clear()
        role_dd = themed_dropdown(
            label="Role",
            options=[ft.DropdownOption(key=r, text=ROLE_LABELS[r])
                     for r in ROLES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=200,
        )
        cat_dd = themed_dropdown(
            label="Category",
            options=[ft.DropdownOption("all")] +
                    [ft.DropdownOption(c) for c in EXPENSE_CATEGORIES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=180, value="all",
        )
        f_d = field("Daily",   "0 = unlimited",
                    keyboard=ft.KeyboardType.NUMBER,
                    expand=False, width=140)
        f_m = field("Monthly", "0 = unlimited",
                    keyboard=ft.KeyboardType.NUMBER,
                    expand=False, width=140)
        f_y = field("Yearly",  "0 = unlimited",
                    keyboard=ft.KeyboardType.NUMBER,
                    expand=False, width=140)

        def save(_):
            err_t.value = ok_t.value = ""
            role = role_dd.value
            cat  = cat_dd.value or "all"
            if not role:
                err_t.value = "Select a role."; page.update(); return
            try:
                d = float(f_d.value or 0)
                m = float(f_m.value or 0)
                y = float(f_y.value or 0)
            except ValueError:
                err_t.value = "Enter valid numbers."
                page.update(); return
            limit_svc.set_limit(cat, d, m, y, role=role)
            ok_t.value = (f"✓ Limit set for "
                           f"{ROLE_LABELS.get(role, role)} / {cat}")
            show_limits(); page.update()

        limits   = limit_svc.get_limits()
        list_col = ft.Column(spacing=6)

        if not limits:
            list_col.controls.append(
                ft.Text("No limits configured. 0 = unlimited.",
                        color=P("muted"), size=13))
        else:
            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Text("Role",    color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Category",color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Daily",   color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Monthly", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Yearly",  color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("",        color=P("muted"), size=11,
                            expand=1),
                ], spacing=8),
                bgcolor=P("accent"), border_radius=8,
                padding=ft.Padding.symmetric(horizontal=14, vertical=8)))

            for lim in limits:
                scope = (ROLE_LABELS.get(lim.role, lim.role)
                         if lim.role else "All Users")

                def del_fn(lid):
                    def fn(_):
                        limit_svc.delete_limit(lid)
                        show_limits(); page.update()
                    return fn

                list_col.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Text(scope, color=PRIMARY,
                                size=13, expand=2),
                        ft.Text(lim.category, color=P("text"),
                                size=13, expand=2),
                        ft.Text(
                            f"${lim.daily:,.0f}"
                            if lim.daily > 0 else "—",
                            color=P("text"), size=13, expand=2),
                        ft.Text(
                            f"${lim.monthly:,.0f}"
                            if lim.monthly > 0 else "—",
                            color=P("text"), size=13, expand=2),
                        ft.Text(
                            f"${lim.yearly:,.0f}"
                            if lim.yearly > 0 else "—",
                            color=P("text"), size=13, expand=2),
                        ft.IconButton(
                            ft.Icons.DELETE_OUTLINE,
                            icon_color=RED, icon_size=16,
                            on_click=del_fn(lim.id), expand=1),
                    ], spacing=8),
                    bgcolor=P("card"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(
                        horizontal=14, vertical=11)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Set Spending Limits", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Control how much each role can spend per period. "
                        "0 means no limit.",
                        color=P("muted"), size=12),
                    divider(),
                    ft.Row([role_dd, cat_dd], spacing=10),
                    ft.Row([f_d, f_m, f_y], spacing=10),
                    ft.Row([
                        btn_primary("Save Limit",
                                     icon=ft.Icons.LOCK_OUTLINED,
                                     on_click=save, color=AMBER),
                        err_t, ok_t,
                    ], spacing=10),
                ], spacing=12),
                padding=18,
            ),
            divider(),
            ft.Text("Current Limits", color=P("text"),
                    size=14, weight=ft.FontWeight.W_600),
            list_col,
        ]

    # ── Claim Routing ─────────────────────────────────────────────────────────
    def show_routing():
        content.controls.clear()
        from_dd = themed_dropdown(
            label="Claims FROM this role",
            options=[ft.DropdownOption(key=r, text=ROLE_LABELS[r])
                     for r in ROLES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=True,
        )
        to_dd = themed_dropdown(
            label="Send claims TO this role",
            options=[ft.DropdownOption(key=r, text=ROLE_LABELS[r])
                     for r in ["admin","manager","accountant","hr"]],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=True,
        )

        def save(_):
            err_t.value = ok_t.value = ""
            if not from_dd.value or not to_dd.value:
                err_t.value = "Both fields required."
                page.update(); return
            routing_svc.set_routing(from_dd.value, to_dd.value)
            ok_t.value = (f"✓ {ROLE_LABELS[from_dd.value]} claims "
                           f"→ {ROLE_LABELS[to_dd.value]}")
            show_routing(); page.update()

        routings  = routing_svc.get_all()
        list_col  = ft.Column(spacing=6)

        if not routings:
            list_col.controls.append(
                ft.Text("No routing configured. "
                        "Default: all claims go to Manager.",
                        color=P("muted"), size=12))
        else:
            for r in routings:
                list_col.controls.append(panel(
                    ft.Row([
                        status_badge(
                            ROLE_LABELS.get(r.from_role, r.from_role),
                            color=PRIMARY),
                        ft.Icon(ft.Icons.ARROW_FORWARD,
                                color=P("muted"), size=18),
                        status_badge(
                            ROLE_LABELS.get(r.to_role, r.to_role),
                            color=BLUE),
                        ft.Container(expand=True),
                        ft.Text("Auto-routes expense claims",
                                color=P("muted"), size=11),
                    ], spacing=10),
                    padding=14,
                    radius=10,
                ))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Claim Routing", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Set which role receives expense claims "
                        "from each role. "
                        "Staff can also attach receipts & documents.",
                        color=P("muted"), size=12),
                    divider(),
                    ft.Row([from_dd, to_dd], spacing=10),
                    ft.Row([
                        btn_primary("Set Routing",
                                     icon=ft.Icons.ROUTE_OUTLINED,
                                     on_click=save, color=BLUE),
                        err_t, ok_t,
                    ], spacing=10),
                ], spacing=12),
                padding=18,
            ),
            divider(),
            ft.Text("Current Routing", color=P("text"),
                    size=14, weight=ft.FontWeight.W_600),
            list_col,
        ]

    # ── Security ──────────────────────────────────────────────────────────────
    def show_security():
        content.controls.clear()
        user    = auth.current_user
        mfa_state = auth.mfa_status()
        mfa_enabled = bool(mfa_state.get("enabled"))
        mfa_required = bool(mfa_state.get("required_globally"))
        mfa_secret_display = ft.Text("", color=P("muted"), size=11, selectable=True)
        mfa_uri_display = ft.Text("", color=P("muted"), size=10, selectable=True)
        f_mfa_code = field(
            "Authenticator code",
            "6-digit code",
            keyboard=ft.KeyboardType.NUMBER,
            icon=ft.Icons.PHONE_ANDROID_OUTLINED,
        )
        f_mfa_disable_pw = field("Password", password=True, icon=ft.Icons.LOCK_OUTLINED)
        f_mfa_disable_code = field(
            "Authenticator code",
            "6-digit code",
            password=False,
            icon=ft.Icons.VERIFIED_USER_OUTLINED,
        )
        mfa_setup_panel = ft.Column(spacing=8, visible=not mfa_enabled)
        mfa_enabled_panel = ft.Column(spacing=8, visible=mfa_enabled)

        def start_mfa(_):
            err_t.value = ok_t.value = ""
            try:
                data = auth.begin_mfa_enrollment()
                mfa_secret_display.value = f"Secret: {data['secret']}"
                mfa_uri_display.value = data.get("provisioning_uri") or ""
                ok_t.value = "Scan the URI in your authenticator app, then enter the code below."
                page.update()
            except ValueError as e:
                err_t.value = str(e)
                page.update()

        def confirm_mfa(_):
            err_t.value = ok_t.value = ""
            try:
                auth.complete_mfa_enrollment(f_mfa_code.value or "")
                ok_t.value = "✓ Two-factor authentication enabled."
                show_security()
                page.update()
            except ValueError as e:
                err_t.value = str(e)
                page.update()

        def disable_mfa(_):
            err_t.value = ok_t.value = ""
            try:
                auth.disable_mfa(
                    f_mfa_disable_pw.value or "",
                    f_mfa_disable_code.value or "",
                )
                ok_t.value = "✓ Two-factor authentication disabled."
                show_security()
                page.update()
            except ValueError as e:
                err_t.value = str(e)
                page.update()

        mfa_setup_panel.controls = [
            ft.Text(
                "Protect your account with an authenticator app (Google Authenticator, Authy, etc.).",
                color=P("muted"),
                size=12,
            ),
            ft.Text(
                "Required for all users when MFA_REQUIRED=true on the server."
                if mfa_required
                else "Optional — recommended for administrators.",
                color=AMBER if mfa_required else P("muted"),
                size=11,
            ),
            btn_primary("Start MFA Setup", icon=ft.Icons.SECURITY, on_click=start_mfa),
            mfa_secret_display,
            mfa_uri_display,
            f_mfa_code,
            btn_primary("Confirm & Enable MFA", on_click=confirm_mfa, color=GREEN),
        ]
        mfa_enabled_panel.controls = [
            ft.Text("Two-factor authentication is enabled for your account.", color=GREEN, size=12),
            f_mfa_disable_pw,
            f_mfa_disable_code,
            btn_outline("Disable MFA", icon=ft.Icons.NO_ENCRYPTION_GPP_BAD, on_click=disable_mfa),
        ]

        f_old   = field("Current Password", password=True,
                        icon=ft.Icons.LOCK_OUTLINED)
        f_new   = field("New Password", "8+ chars, upper/lower, number, symbol",
                        password=True, icon=ft.Icons.LOCK_RESET_OUTLINED)
        f_conf  = field("Confirm New Password", password=True,
                        icon=ft.Icons.LOCK_OUTLINED)

        def change_pw(_):
            err_t.value = ok_t.value = ""
            old  = f_old.value or ""
            new  = f_new.value or ""
            conf = f_conf.value or ""
            if not old or not new:
                err_t.value = "All fields required."
                page.update(); return
            if new != conf:
                err_t.value = "New passwords don't match."
                page.update(); return
            try:
                # Verify old password first
                auth.login(user.email, old)
                from services.services import UserManagementService
                user_svc.reset_password(user.id, new)
                ok_t.value = "✓ Password changed successfully."
                f_old.value = f_new.value = f_conf.value = ""
                page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Two-Factor Authentication", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    divider(),
                    mfa_setup_panel,
                    mfa_enabled_panel,
                ], spacing=12),
                padding=18,
            ),
            panel(
                ft.Column([
                    ft.Text("Change Password", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    divider(),
                    f_old, f_new, f_conf,
                    ft.Row([
                        btn_primary("Change Password",
                                     icon=ft.Icons.SECURITY_OUTLINED,
                                     on_click=change_pw, color=AMBER),
                        err_t, ok_t,
                    ], spacing=10),
                ], spacing=12),
                padding=18,
            ),
        ]

    # ── Admin Approvals Center ────────────────────────────────────────────────
    def show_approvals():
        content.controls.clear()
        uid = current_user.id if current_user else None

        pending_discounts = sales_svc.get_discount_requests("pending")
        pending_incoming_transfers = inv_svc.list_pending_incoming_inventory_transfers()
        pending_claims = hr_svc.get_claims(status="draft")
        pending_leaves = hr_svc.get_leave_requests(status="pending")

        discounts_col = ft.Column(spacing=6)
        for d in pending_discounts:
            def approve_discount(_, rid=d.id):
                err_t.value = ok_t.value = ""
                try:
                    sales_svc.approve_discount_request(rid, uid)
                    ok_t.value = "Discount request approved."
                    show_approvals(); page.update()
                except Exception as ex:
                    err_t.value = str(ex); page.update()

            def reject_discount(_, rid=d.id):
                err_t.value = ok_t.value = ""
                try:
                    sales_svc.reject_discount_request(rid, uid, "Rejected in Admin Portal")
                    ok_t.value = "Discount request rejected."
                    show_approvals(); page.update()
                except Exception as ex:
                    err_t.value = str(ex); page.update()

            discounts_col.controls.append(
                panel(
                    ft.Row([
                        ft.Text(f"{d.product_name} x{d.quantity}", color=P("text"), size=12, expand=3),
                        ft.Text(f"{d.discount_percentage:.1f}%", color=AMBER, size=12, expand=1),
                        ft.Text(f"By user #{d.requested_by}", color=P("muted"), size=11, expand=2),
                        ft.Row([
                            ft.Button("Approve", on_click=approve_discount, style=ft.ButtonStyle(bgcolor=GREEN, color=WHITE)),
                            ft.OutlinedButton("Reject", on_click=reject_discount),
                        ], spacing=8, expand=2),
                    ], spacing=8),
                    padding=10,
                    radius=10,
                )
            )
        if not discounts_col.controls:
            discounts_col.controls.append(ft.Text("No pending discount approvals.", color=P("muted"), size=12))

        transfers_col = ft.Column(spacing=6)
        for t in pending_incoming_transfers:
            tid = int(t.get("id"))

            def approve_transfer(_, rid=tid):
                err_t.value = ok_t.value = ""
                try:
                    inv_svc.approve_inventory_transfer(rid)
                    ok_t.value = "Inventory transfer approved."
                    show_approvals(); page.update()
                except Exception as ex:
                    err_t.value = str(ex); page.update()

            def reject_transfer(_, rid=tid):
                err_t.value = ok_t.value = ""
                try:
                    inv_svc.reject_inventory_transfer(rid)
                    ok_t.value = "Inventory transfer rejected."
                    show_approvals(); page.update()
                except Exception as ex:
                    err_t.value = str(ex); page.update()

            transfers_col.controls.append(
                panel(
                    ft.Row([
                        ft.Text(f"From: {t.get('from_name') or '—'}", color=P("text"), size=12, expand=2),
                        ft.Text(t.get("summary") or "—", color=P("muted"), size=11, expand=4),
                        ft.Row([
                            ft.Button("Approve", on_click=approve_transfer, style=ft.ButtonStyle(bgcolor=GREEN, color=WHITE)),
                            ft.OutlinedButton("Reject", on_click=reject_transfer),
                        ], spacing=8, expand=2),
                    ], spacing=8),
                    padding=10,
                    radius=10,
                )
            )
        if not transfers_col.controls:
            transfers_col.controls.append(ft.Text("No pending incoming inventory transfers.", color=P("muted"), size=12))

        claims_col = ft.Column(spacing=6)
        for c in pending_claims:
            def approve_claim(_, cid=c.id):
                err_t.value = ok_t.value = ""
                try:
                    hr_svc.approve_claim(cid, uid)
                    ok_t.value = "Expense claim approved."
                    show_approvals(); page.update()
                except Exception as ex:
                    err_t.value = str(ex); page.update()

            def reject_claim(_, cid=c.id):
                err_t.value = ok_t.value = ""
                try:
                    hr_svc.reject_claim(cid)
                    ok_t.value = "Expense claim rejected."
                    show_approvals(); page.update()
                except Exception as ex:
                    err_t.value = str(ex); page.update()

            claims_col.controls.append(
                panel(
                    ft.Row([
                        ft.Text(c.title, color=P("text"), size=12, expand=3),
                        ft.Text(f"{c.amount:,.2f}", color=AMBER, size=12, expand=1),
                        ft.Row([
                            ft.Button("Approve", on_click=approve_claim, style=ft.ButtonStyle(bgcolor=GREEN, color=WHITE)),
                            ft.OutlinedButton("Reject", on_click=reject_claim),
                        ], spacing=8, expand=2),
                    ], spacing=8),
                    padding=10,
                    radius=10,
                )
            )
        if not claims_col.controls:
            claims_col.controls.append(ft.Text("No pending expense claims.", color=P("muted"), size=12))

        leaves_col = ft.Column(spacing=6)
        for lv in pending_leaves:
            def approve_leave(_, lid=lv.id):
                err_t.value = ok_t.value = ""
                try:
                    hr_svc.approve_leave(lid, uid)
                    ok_t.value = "Leave request approved."
                    show_approvals(); page.update()
                except Exception as ex:
                    err_t.value = str(ex); page.update()

            def reject_leave(_, lid=lv.id):
                err_t.value = ok_t.value = ""
                try:
                    hr_svc.reject_leave(lid)
                    ok_t.value = "Leave request rejected."
                    show_approvals(); page.update()
                except Exception as ex:
                    err_t.value = str(ex); page.update()

            leaves_col.controls.append(
                panel(
                    ft.Row([
                        ft.Text(f"Employee #{lv.employee_id}", color=P("text"), size=12, expand=2),
                        ft.Text(f"{lv.start_date} → {lv.end_date}", color=P("muted"), size=11, expand=3),
                        ft.Row([
                            ft.Button("Approve", on_click=approve_leave, style=ft.ButtonStyle(bgcolor=GREEN, color=WHITE)),
                            ft.OutlinedButton("Reject", on_click=reject_leave),
                        ], spacing=8, expand=2),
                    ], spacing=8),
                    padding=10,
                    radius=10,
                )
            )
        if not leaves_col.controls:
            leaves_col.controls.append(ft.Text("No pending leave requests.", color=P("muted"), size=12))

        content.controls += [
            section_title("Approvals Center"),
            ft.Text(
                "Approve or reject pending operational activities.",
                color=P("muted"),
                size=12,
            ),
            ft.Row([status_badge("Discounts", str(len(pending_discounts)), AMBER),
                    status_badge("Transfers", str(len(pending_incoming_transfers)), BLUE),
                    status_badge("Claims", str(len(pending_claims)), RED),
                    status_badge("Leaves", str(len(pending_leaves)), GREEN)], spacing=8, wrap=True),
            ft.Row([err_t, ok_t], spacing=10),
            ft.Text("Discount Requests", color=P("text"), size=13, weight=ft.FontWeight.W_600),
            discounts_col,
            divider(),
            ft.Text("Incoming Inventory Transfers", color=P("text"), size=13, weight=ft.FontWeight.W_600),
            transfers_col,
            divider(),
            ft.Text("Expense Claims", color=P("text"), size=13, weight=ft.FontWeight.W_600),
            claims_col,
            divider(),
            ft.Text("Leave Requests", color=P("text"), size=13, weight=ft.FontWeight.W_600),
            leaves_col,
        ]

    # ── Admin Business Reports (format + category export) ─────────────────────
    def show_reports():
        content.controls.clear()
        oid = auth.organization_id
        if not oid:
            content.controls.append(ft.Text("No active workspace.", color=P("muted"), size=12))
            return

        _prof_for_reports = getattr(auth, "current_profile", None)
        _ws_nm_reports = str(getattr(_prof_for_reports, "business_name", None) or "").strip()
        workspace_report_label = _ws_nm_reports if _ws_nm_reports else f"#{oid}"
        report_currency = str(getattr(_prof_for_reports, "currency", "") or "").strip()
        reporting_svc = ReportingService(auth)

        discounts_pending = len(sales_svc.get_discount_requests("pending"))
        xfer_pending_in = len(inv_svc.list_pending_incoming_inventory_transfers())
        claims_pending = len(hr_svc.get_claims(status="draft"))
        leaves_pending = len(hr_svc.get_leave_requests(status="pending"))

        filter_state = {"range": "30d", "module": "all", "format": "excel", "dept": "all"}
        range_labels = {"today": "Today", "7d": "Last 7d", "30d": "Last 30d", "all": "All"}
        # Use industry-familiar report names while keeping filters mapped to the
        # modules/data this system actually supports.
        base_module_labels = {
            "all": "Executive Summary",
            "operations": "Sales & Expense Activity",
            "finance": "Finance & Billing",
            "inventory": "Inventory Control",
            "hr": "HR & Approvals",
            "documents": "Document Register",
        }
        module_labels = dict(base_module_labels)

        timeline = ft.Column(spacing=4, tight=True)
        transfers_col = ft.Column(spacing=4, tight=True)
        audit_col = ft.Column(spacing=4, tight=True)
        preview_col = ft.Column(spacing=6, tight=True)
        report_viewer_col = ft.Column(spacing=6, tight=True)
        range_btns = ft.Row(spacing=6, wrap=True, tight=True)
        module_btns = ft.Row(spacing=6, wrap=True, tight=True)
        err_t = ft.Text("", color=RED, size=12)
        ok_t = ft.Text("", color=GREEN, size=12)
        cached_filtered = {"events": [], "transfers": [], "audits": [], "analytics": []}
        preview_state = {"rows": 10}
        viewer_state = {"page": 1, "page_size": 25, "total_pages": 1}

        employees = hr_svc.get_employees(status=None) or []
        dept_rows = hr_svc.get_departments() or []
        dept_map = {d.id: d.name for d in dept_rows}
        current_uid = getattr(current_user, "id", None)
        my_emp = next((e for e in employees if getattr(e, "user_id", None) == current_uid), None)
        my_dept_id = getattr(my_emp, "department_id", None) if my_emp else None
        if is_admin:
            filter_state["dept"] = "all"
        else:
            filter_state["dept"] = str(my_dept_id) if my_dept_id else "unassigned"
        dept_user_ids_map: dict[int, set[int]] = {}
        for e in employees:
            did = getattr(e, "department_id", None)
            uid = getattr(e, "user_id", None)
            if did is None or uid is None:
                continue
            dept_user_ids_map.setdefault(int(did), set()).add(int(uid))
        all_users = user_svc.get_all_users() if user_svc else []
        user_map = {u.id: u for u in all_users}
        if is_admin:
            dept_options = [ft.DropdownOption(key="all", text="All Departments")] + [
                ft.DropdownOption(key=str(d.id), text=str(d.name or f"Department #{d.id}"))
                for d in dept_rows
            ]
        else:
            dept_options = [
                ft.DropdownOption(
                    key=(str(my_dept_id) if my_dept_id else "unassigned"),
                    text=(dept_map.get(my_dept_id, "Unassigned Department") if my_dept_id else "Unassigned Department"),
                )
            ]

        def _dept_label(key: str) -> str:
            k = str(key or "all")
            if k == "all":
                return "All Departments"
            if k == "unassigned":
                return "Unassigned Department"
            return dept_map.get(int(k), "Department") if k.isdigit() else "Department"

        def _normalize_dept_scope(raw: str | None) -> str:
            if not is_admin:
                return str(my_dept_id) if my_dept_id else "unassigned"
            v = str(raw or "all")
            allowed = {"all"} | {str(d.id) for d in dept_rows}
            return v if v in allowed else "all"

        dept_dd = themed_dropdown(
            label="Department scope",
            value=filter_state["dept"],
            options=dept_options,
            on_select=lambda e: _set_dept(e.control.value),
            width=260,
            dense=True,
        )
        dept_dd.disabled = not is_admin

        def _selected_dept_user_ids() -> set[int] | None:
            did = str(filter_state.get("dept") or "all")
            if did == "all":
                return None
            if did == "unassigned":
                return set()
            if not did.isdigit():
                return set()
            return set(dept_user_ids_map.get(int(did), set()))

        def _module_allowed_for_dept(module_key: str) -> bool:
            if module_key == "all":
                return True
            did = str(filter_state.get("dept") or "all")
            if did == "all":
                return True
            uids = _selected_dept_user_ids()
            if not uids:
                return False
            for uid in uids:
                u = user_map.get(uid)
                if not u:
                    continue
                mods = set(getattr(u, "allowed_modules", []) or [])
                if module_key == "operations" and ({"sales", "expenses"} & mods):
                    return True
                if module_key == "finance" and ("invoices" in mods or "accounts" in mods):
                    return True
                if module_key == "inventory" and "inventory" in mods:
                    return True
                if module_key == "hr" and "hr" in mods:
                    return True
                if module_key == "documents" and "documents" in mods:
                    return True
            return False

        def _refresh_module_labels():
            nonlocal module_labels
            module_labels = {k: v for k, v in base_module_labels.items() if _module_allowed_for_dept(k)}
            if "all" not in module_labels:
                module_labels["all"] = base_module_labels["all"]
            if filter_state["module"] not in module_labels:
                filter_state["module"] = "all"

        with get_session() as db:
            sales_rows = (
                db.query(SaleRow)
                .filter_by(organization_id=oid)
                .order_by(SaleRow.created_at.desc())
                .limit(15)
                .all()
            )
            expense_rows = (
                db.query(ExpenseRow)
                .filter_by(organization_id=oid)
                .order_by(ExpenseRow.created_at.desc())
                .limit(15)
                .all()
            )
            inv_rows = (
                db.query(InvoiceRow)
                .filter_by(organization_id=oid)
                .order_by(InvoiceRow.created_at.desc())
                .limit(15)
                .all()
            )
            product_rows = (
                db.query(ProductRow)
                .filter_by(organization_id=oid)
                .order_by(ProductRow.name.asc())
                .all()
            )
            doc_rows = (
                db.query(StaffDocumentRow)
                .filter_by(organization_id=oid)
                .order_by(StaffDocumentRow.created_at.desc())
                .limit(15)
                .all()
            )
            claim_rows = (
                db.query(ExpenseClaimRow)
                .filter_by(organization_id=oid)
                .order_by(ExpenseClaimRow.created_at.desc())
                .limit(20)
                .all()
            )
            leave_rows = (
                db.query(LeaveRequestRow)
                .filter_by(organization_id=oid)
                .order_by(LeaveRequestRow.created_at.desc())
                .limit(20)
                .all()
            )
            disc_rows = (
                db.query(DiscountRequestRow)
                .filter_by(organization_id=oid)
                .order_by(DiscountRequestRow.created_at.desc())
                .limit(20)
                .all()
            )
            xfer_rows = (
                db.query(InventoryTransferRow)
                .filter(
                    (InventoryTransferRow.from_organization_id == oid)
                    | (InventoryTransferRow.to_organization_id == oid)
                )
                .order_by(InventoryTransferRow.created_at.desc())
                .limit(20)
                .all()
            )

        events = []
        for r in sales_rows:
            events.append((r.created_at, "Sale", f"{r.product_name} x{r.quantity}", getattr(r, "created_by", None)))
        for r in expense_rows:
            events.append((r.created_at, "Expense", f"{r.title} ({r.amount:,.2f})", getattr(r, "created_by", None)))
        for r in inv_rows:
            events.append((r.created_at, "Invoice", f"{r.invoice_number} • {r.status}", getattr(r, "created_by", None)))
        for r in doc_rows:
            events.append((r.created_at, "Document", f"{r.title} • {r.status}", getattr(r, "uploaded_by", None)))
        # Inventory snapshot rows ensure Inventory report always has structured values.
        report_generated_at = datetime.now()

        def _inventory_ref_segment(label: str) -> str:
            t = unicodedata.normalize("NFKC", (label or "").strip()).casefold()
            return " ".join(t.split())

        def _business_initials(business_name: str) -> str:
            """First letter of each word in the workspace business name (true initials)."""
            raw = unicodedata.normalize("NFKC", (business_name or "").strip())
            if not raw:
                return "XX"
            tokens = raw.split()
            letters: list[str] = []
            for t in tokens:
                picked = False
                for c in t:
                    if c.isalpha():
                        letters.append(c.upper())
                        picked = True
                        break
                if not picked:
                    for c in t:
                        if c.isalnum():
                            letters.append(c.upper())
                            break
            return ("".join(letters)[:8] or "XX")

        def _inventory_report_reference(*, item_name: str, created_at: datetime | None, product_id: int) -> str:
            """Stable code: business initials, entry time, row id, fingerprint (item baked into hash)."""
            prof = getattr(auth, "current_profile", None)
            biz_raw = str(getattr(prof, "business_name", "") or "")
            initials = _business_initials(biz_raw)
            biz = _inventory_ref_segment(biz_raw)
            item = _inventory_ref_segment(str(item_name or ""))
            entered_iso = ""
            stamp = ""
            if created_at is not None:
                try:
                    entered_iso = created_at.isoformat(sep=" ", timespec="seconds")
                    stamp = created_at.strftime("%Y%m%d%H%M%S")
                except Exception:
                    entered_iso = str(created_at)
                    stamp = ""
            pid = max(0, int(product_id or 0))
            seed = "\x1f".join((biz, item, entered_iso, str(pid)))
            digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
            fp = digest[:6].upper()
            if stamp:
                return f"{initials}-{stamp}-{pid:05d}-{fp}"
            return f"{initials}-NODATE-{pid:05d}-{fp}"

        for p in (product_rows or []):
            pid = int(getattr(p, "id", 0) or 0)
            qty_now = int(getattr(p, "stock", 0) or 0)
            min_stock = int(getattr(p, "min_stock", 0) or 0)
            initial_stock = int(getattr(p, "initial_stock", qty_now) or 0)
            if qty_now <= 0:
                status = "OUT"
            elif qty_now <= min_stock:
                status = "LOW"
            else:
                status = "OK"
            created_raw = getattr(p, "created_at", None)
            added_note = (
                format_datetime_for_auth(created_raw, auth, "%Y-%m-%d %H:%M", "")
                if created_raw
                else ""
            )
            item_nm = str(getattr(p, "name", "Item") or "Item")
            events.append(
                (
                    report_generated_at,
                    "Inventory",
                    {
                        "reference": _inventory_report_reference(
                            item_name=item_nm, created_at=created_raw, product_id=pid
                        ),
                        "item": item_nm,
                        "qty_in_stock": qty_now,
                        "initial_stock": initial_stock,
                        "min_stock": min_stock,
                        "status": status,
                        "actor": "System",
                        "notes": added_note or "—",
                    },
                    "system",
                )
            )
        events.sort(key=lambda x: x[0] or datetime.min, reverse=True)

        audits = []
        for r in disc_rows:
            st = (r.status or "").strip().lower()
            if st in ("approved", "rejected"):
                audits.append((r.created_at, "Discount", st.title(), r.approved_by, f"{r.product_name} x{r.quantity}", getattr(r, "requested_by", None)))
        for r in claim_rows:
            st = (r.status or "").strip().lower()
            if st in ("approved", "rejected"):
                claimant_uid = next((getattr(e, "user_id", None) for e in employees if getattr(e, "id", None) == getattr(r, "employee_id", None)), None)
                audits.append((r.created_at, "Claim", st.title(), r.approved_by, r.title, claimant_uid))
        for r in leave_rows:
            st = (r.status or "").strip().lower()
            if st in ("approved", "rejected"):
                requester_uid = next((getattr(e, "user_id", None) for e in employees if getattr(e, "id", None) == getattr(r, "employee_id", None)), None)
                audits.append((r.created_at, "Leave", st.title(), r.approved_by, f"Emp #{r.employee_id}", requester_uid))
        for r in xfer_rows:
            st = (r.status or "").strip().lower()
            if st in ("approved", "rejected", "cancelled"):
                audits.append((r.approved_at or r.created_at, "Transfer", st.title(), r.approved_by, f"#{r.id}", getattr(r, "created_by", None)))
        audits.sort(key=lambda x: x[0] or datetime.min, reverse=True)

        def _in_selected_range(dt_obj: datetime | None) -> bool:
            if dt_obj is None:
                return False
            mode = (filter_state["range"] or "30d").strip().lower()
            today = date.today()
            d = dt_obj.date()
            if mode == "all":
                return True
            if mode == "today":
                return d == today
            if mode == "7d":
                return d >= (today - timedelta(days=7))
            return d >= (today - timedelta(days=30))

        def _event_module(kind: str) -> str:
            k = (kind or "").strip().lower()
            if k in ("invoice",):
                return "finance"
            if k in ("document",):
                return "documents"
            if k in ("inventory",):
                return "inventory"
            if k in ("sale", "expense"):
                return "operations"
            return "operations"

        def _audit_module(area: str) -> str:
            a = (area or "").strip().lower()
            if a == "transfer":
                return "inventory"
            if a in ("claim", "leave"):
                return "hr"
            if a == "discount":
                return "finance"
            return "operations"

        def _excel_col_name(idx: int) -> str:
            i = idx + 1
            out = ""
            while i > 0:
                i, rem = divmod(i - 1, 26)
                out = chr(65 + rem) + out
            return out

        # Column order: identifiers/time first, then inventory facts (item → … → min),
        # then context (actor, section, type) and notes.
        _REPORT_HEADERS = [
            "reference",
            "timestamp",
            "item",
            "status",
            "qty_in_stock",
            "initial_stock",
            "min_stock",
            "actor",
            "section",
            "type",
            "notes",
        ]

        def _event_report_row(dt, kind, msg, actor_uid):
            ts = format_datetime_for_auth(dt, auth, "%Y-%m-%d %H:%M", "")
            actor = f"user #{actor_uid}" if actor_uid else ""
            row = ["", ts, "", "", "", "", "", actor, "activity", str(kind or ""), ""]
            k = str(kind or "").strip().lower()
            if k == "inventory":
                payload = msg if isinstance(msg, dict) else {}
                row[0] = str(payload.get("reference", ""))
                row[2] = str(payload.get("item", ""))
                row[3] = str(payload.get("status", ""))
                row[4] = payload.get("qty_in_stock", "")
                row[5] = payload.get("initial_stock", "")
                row[6] = payload.get("min_stock", "")
                row[7] = str(payload.get("actor", actor or "System"))
                row[10] = str(payload.get("notes", ""))
                return row

            row[10] = str(msg or "")
            return row

        def _transfer_report_row(r):
            d = format_datetime_for_auth(r.created_at, auth, "%Y-%m-%d %H:%M", "")
            direction = "OUT" if int(r.from_organization_id or 0) == int(oid) else "IN"
            actor = f"user #{getattr(r, 'created_by', '')}" if getattr(r, "created_by", None) else ""
            return [
                f"TRF-{int(getattr(r, 'id', 0) or 0):05d}",
                d,
                "",
                (r.status or "").title(),
                "",
                "",
                "",
                actor,
                "transfer",
                direction,
                f"from {getattr(r, 'from_organization_id', '')} to {getattr(r, 'to_organization_id', '')}",
            ]

        def _audit_report_row(dt, area, decision, approver, subject):
            return [
                "",
                format_datetime_for_auth(dt, auth, "%Y-%m-%d %H:%M", ""),
                "",
                str(decision or ""),
                "",
                "",
                "",
                f"user #{approver}" if approver else "",
                "audit",
                str(area or ""),
                str(subject or ""),
            ]

        def _analytics_dt(value):
            if isinstance(value, datetime):
                return value
            if not isinstance(value, str):
                return None
            raw = value.strip()
            if not raw:
                return None
            raw = raw.replace("T", " ").replace("Z", "+00:00")
            for candidate in (raw, raw[:19], raw[:16], raw[:10]):
                try:
                    if len(candidate) <= 10:
                        return datetime.combine(date.fromisoformat(candidate), datetime.min.time())
                    return datetime.fromisoformat(candidate)
                except Exception:
                    continue
            return None

        def _business_analytics_rows() -> list[dict]:
            dept_name = _dept_label(filter_state["dept"])
            report_type = str(filter_state["module"] or "all")
            rows: list[dict] = []
            for dt, kind, msg, actor_uid in cached_filtered["events"]:
                payload = msg if isinstance(msg, dict) else {}
                k = str(kind or "").strip().lower()
                row = canonical_report_row(
                    report_family="business",
                    report_type=report_type,
                    report_name="Business Report",
                    workspace_id=oid,
                    workspace_name=workspace_report_label,
                    department_name=dept_name,
                    source_module=_event_module(kind),
                    record_type=k,
                    reference=payload.get("reference", "") if k == "inventory" else "",
                    event_timestamp=dt,
                    actor_user_id=actor_uid,
                    actor_name=str(payload.get("actor", "")) if k == "inventory" else (f"user #{actor_uid}" if actor_uid else ""),
                    status=str(payload.get("status", "")) if k == "inventory" else "",
                    category=str(kind or ""),
                    currency=report_currency,
                    item_name=str(payload.get("item", "")) if k == "inventory" else "",
                    qty_in_stock=payload.get("qty_in_stock", None) if k == "inventory" else None,
                    initial_stock=payload.get("initial_stock", None) if k == "inventory" else None,
                    min_stock=payload.get("min_stock", None) if k == "inventory" else None,
                    notes=str(payload.get("notes", "")) if k == "inventory" else str(msg or ""),
                )
                rows.append(row)
            for r in cached_filtered["transfers"]:
                rows.append(
                    canonical_report_row(
                        report_family="business",
                        report_type=report_type,
                        report_name="Business Report",
                        workspace_id=oid,
                        workspace_name=workspace_report_label,
                        department_name=dept_name,
                        source_module="inventory",
                        record_type="transfer",
                        record_id=getattr(r, "id", None),
                        reference=f"TRF-{int(getattr(r, 'id', 0) or 0):05d}",
                        event_timestamp=getattr(r, "created_at", None),
                        actor_user_id=getattr(r, "created_by", None),
                        actor_name=f"user #{getattr(r, 'created_by', '')}" if getattr(r, "created_by", None) else "",
                        status=(getattr(r, "status", "") or "").title(),
                        category="Inventory Transfer",
                        currency=report_currency,
                        notes=f"from {getattr(r, 'from_organization_id', '')} to {getattr(r, 'to_organization_id', '')}",
                    )
                )
            for dt, area, decision, approver, subject, actor_uid in cached_filtered["audits"]:
                rows.append(
                    canonical_report_row(
                        report_family="business",
                        report_type=report_type,
                        report_name="Business Report",
                        workspace_id=oid,
                        workspace_name=workspace_report_label,
                        department_name=dept_name,
                        source_module=_audit_module(area),
                        record_type=str(area or "").strip().lower(),
                        event_timestamp=dt,
                        actor_user_id=actor_uid,
                        actor_name=f"user #{actor_uid}" if actor_uid else "",
                        owner_name=f"user #{approver}" if approver else "",
                        status=str(decision or ""),
                        category="Approval Audit",
                        currency=report_currency,
                        notes=str(subject or ""),
                    )
                )
            rows.sort(key=lambda r: _analytics_dt(r.get("event_timestamp")) or datetime.min, reverse=True)
            return rows

        def _business_analytics_summary(rows: list[dict]) -> dict:
            by_type: dict[str, int] = {}
            for row in rows:
                key = str(row.get("record_type", "") or "unknown")
                by_type[key] = by_type.get(key, 0) + 1
            return {
                "rows": len(rows),
                "report_type": str(filter_state["module"] or "all"),
                "department": _dept_label(filter_state["dept"]),
                "by_record_type": by_type,
            }

        def _business_rows_from_analytics(rows: list[dict]) -> list[list]:
            table_rows = [list(_REPORT_HEADERS)]
            for row in rows:
                rec_type = str(row.get("record_type", "") or "").strip().lower()
                src = str(row.get("source_module", "") or "").strip().lower()
                ts_val = _analytics_dt(row.get("event_timestamp"))
                ts = format_datetime_for_auth(ts_val, auth, "%Y-%m-%d %H:%M", "") if ts_val else str(row.get("event_timestamp", "") or "")
                section = "audit" if str(row.get("category", "")).strip().lower() == "approval audit" else ("transfer" if rec_type == "transfer" else "activity")
                table_rows.append(
                    [
                        str(row.get("reference", "") or ""),
                        ts,
                        str(row.get("item_name", "") or ""),
                        str(row.get("status", "") or ""),
                        row.get("qty_in_stock", "") if row.get("qty_in_stock", None) is not None else "",
                        row.get("initial_stock", "") if row.get("initial_stock", None) is not None else "",
                        row.get("min_stock", "") if row.get("min_stock", None) is not None else "",
                        str(row.get("actor_name", "") or row.get("owner_name", "") or ""),
                        section,
                        rec_type.title() if rec_type else src.title(),
                        str(row.get("notes", "") or ""),
                    ]
                )
            return table_rows

        def _excel_preview(rows: list[list[str]], *, max_rows: int | None = None, height: int = 320) -> ft.Control:
            limit = (max_rows + 1) if max_rows is not None else len(rows)
            visible_rows = [list(r) for r in rows[:limit]]
            if len(visible_rows) <= 1:
                return ft.Text("No records in selected report scope.", color=P("muted"), size=12)
            col_count = max(len(r) for r in visible_rows)
            for r in visible_rows:
                if len(r) < col_count:
                    r.extend([""] * (col_count - len(r)))

            top_header = ft.Row(
                [ft.Container(width=44)] + [
                    ft.Container(
                        width=150,
                        alignment=ft.Alignment.CENTER,
                        bgcolor=P("accent"),
                        border=ft.Border.all(1, P("border")),
                        padding=ft.Padding.symmetric(horizontal=6, vertical=6),
                        content=ft.Text(_excel_col_name(c), color=P("muted"), size=10, weight=ft.FontWeight.W_600),
                    )
                    for c in range(col_count)
                ],
                spacing=0,
            )

            sheet_rows: list[ft.Control] = []
            for ridx, row_vals in enumerate(visible_rows):
                sheet_rows.append(
                    ft.Row(
                        [
                            ft.Container(
                                width=44,
                                alignment=ft.Alignment.CENTER,
                                bgcolor=P("accent"),
                                border=ft.Border.all(1, P("border")),
                                padding=ft.Padding.symmetric(horizontal=4, vertical=6),
                                content=ft.Text(str(ridx + 1), color=P("muted"), size=10, weight=ft.FontWeight.W_600),
                            )
                        ] + [
                            ft.Container(
                                width=150,
                                border=ft.Border.all(1, P("border")),
                                bgcolor=P("card") if ridx == 0 else P("surface"),
                                padding=ft.Padding.symmetric(horizontal=6, vertical=6),
                                content=ft.Text(str(v), color=P("text"), size=11, no_wrap=True),
                            )
                            for v in row_vals
                        ],
                        spacing=0,
                    )
                )
            return ft.Container(
                height=height,
                bgcolor=P("surface"),
                border=ft.Border.all(1, P("border")),
                border_radius=8,
                padding=ft.Padding.all(8),
                content=ft.Column(
                    [top_header, ft.Column(sheet_rows, spacing=0, scroll=ft.ScrollMode.AUTO)],
                    spacing=0,
                    tight=True,
                ),
            )

        def _render_reports():
            timeline.controls.clear()
            transfers_col.controls.clear()
            audit_col.controls.clear()
            preview_col.controls.clear()
            report_viewer_col.controls.clear()
            mod = (filter_state["module"] or "all").strip().lower()
            dept_user_ids = _selected_dept_user_ids()
            def _event_allowed(evt) -> bool:
                dt_val, kind, _msg, actor_uid = evt
                if not _in_selected_range(dt_val):
                    return False
                if mod != "all" and _event_module(kind) != mod:
                    return False
                if dept_user_ids is None:
                    return True
                if actor_uid is not None:
                    return actor_uid in dept_user_ids
                # Inventory snapshots are workspace-level; keep visible under dept filter.
                return _event_module(kind) == "inventory"

            filtered_events = [
                x for x in events
                if _event_allowed(x)
            ]
            filtered_transfers = []
            for r in xfer_rows:
                if not _in_selected_range(r.created_at):
                    continue
                if mod not in ("all", "inventory"):
                    continue
                created_by = getattr(r, "created_by", None)
                if dept_user_ids is not None and created_by is not None and created_by not in dept_user_ids:
                    continue
                filtered_transfers.append(r)
            filtered_audits = [
                x for x in audits
                if _in_selected_range(x[0])
                and (mod == "all" or _audit_module(x[1]) == mod)
                and (
                    dept_user_ids is None
                    or (x[5] in dept_user_ids if x[5] is not None else _audit_module(x[1]) == "inventory")
                )
            ]
            cached_filtered["events"] = filtered_events
            cached_filtered["transfers"] = filtered_transfers
            cached_filtered["audits"] = filtered_audits
            cached_filtered["analytics"] = _business_analytics_rows()

            preview_col.controls.append(
                ft.Row(
                    [
                        ft.Text(f"Category: {module_labels.get(mod, 'All Modules')}", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                        ft.Container(expand=True),
                        ft.Text(f"Department: {_dept_label(filter_state['dept'])}", color=P("muted"), size=11),
                    ],
                    spacing=8,
                )
            )
            preview_col.controls.append(
                ft.Row(
                    [
                        status_badge("Activity", str(len(filtered_events)), BLUE),
                        status_badge("Transfers", str(len(filtered_transfers)), AMBER),
                        status_badge("Audits", str(len(filtered_audits)), GREEN),
                    ],
                    spacing=8,
                    wrap=True,
                )
            )
            preview_col.controls.append(divider())

            preview_rows = _business_rows_from_analytics(cached_filtered["analytics"])

            fmt = (filter_state.get("format") or "excel").strip().lower()
            if len(preview_rows) <= 1:
                preview_col.controls.append(ft.Text("No records in selected report scope.", color=P("muted"), size=12))
            elif fmt in ("excel", "csv", "json"):
                preview_col.controls.append(_excel_preview(preview_rows, max_rows=preview_state["rows"], height=300))
            elif fmt == "word":
                preview_col.controls.append(ft.Text("Word preview", color=P("text"), size=12, weight=ft.FontWeight.W_600))
                for row in preview_rows[1 : preview_state["rows"] + 1]:
                    preview_col.controls.append(
                        ft.Text(" | ".join(str(x) for x in row[1:]), color=P("text"), size=11)
                    )
            else:
                preview_col.controls.append(ft.Text("PowerPoint preview", color=P("text"), size=12, weight=ft.FontWeight.W_600))
                preview_col.controls.append(ft.Text("Slide 1: Cover + filters", color=P("muted"), size=11))
                preview_col.controls.append(ft.Text("Slide 2: Highlights", color=P("muted"), size=11))
                for row in preview_rows[1 : min(len(preview_rows), preview_state["rows"] + 1)]:
                    preview_col.controls.append(
                        ft.Text(f"- {' | '.join(str(x) for x in row[1:4])}", color=P("text"), size=11)
                    )

            # Main viewer pane (uses the large area below controls)
            total_records = max(0, len(preview_rows) - 1)
            viewer_state["total_pages"] = max(
                1,
                (total_records + int(viewer_state["page_size"]) - 1) // int(viewer_state["page_size"]),
            )
            if viewer_state["page"] < 1:
                viewer_state["page"] = 1
            if viewer_state["page"] > viewer_state["total_pages"]:
                viewer_state["page"] = viewer_state["total_pages"]
            start = (int(viewer_state["page"]) - 1) * int(viewer_state["page_size"])
            end = start + int(viewer_state["page_size"])
            page_rows = [preview_rows[0]] + preview_rows[1:][start:end]

            report_viewer_col.controls.append(
                ft.Row(
                    [
                        ft.Text(
                            f"Rows {start + 1 if total_records else 0}-{min(end, total_records)} of {total_records}",
                            color=P("muted"),
                            size=11,
                        ),
                        ft.Container(expand=True),
                        ft.OutlinedButton(
                            "Prev",
                            icon=ft.Icons.CHEVRON_LEFT_OUTLINED,
                            on_click=lambda e: _viewer_prev(),
                            disabled=viewer_state["page"] <= 1,
                        ),
                        ft.Text(
                            f"Page {viewer_state['page']}/{viewer_state['total_pages']}",
                            color=P("text"),
                            size=11,
                        ),
                        ft.OutlinedButton(
                            "Next",
                            icon=ft.Icons.CHEVRON_RIGHT_OUTLINED,
                            on_click=lambda e: _viewer_next(),
                            disabled=viewer_state["page"] >= viewer_state["total_pages"],
                        ),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )

            if len(page_rows) <= 1:
                report_viewer_col.controls.append(
                    ft.Text("No report data for selected filters/scope.", color=P("muted"), size=12)
                )
            elif fmt == "excel":
                report_viewer_col.controls.append(
                    _excel_preview(page_rows, max_rows=None, height=420)
                )
            elif fmt == "word":
                report_viewer_col.controls.append(
                    ft.Text("Document View", color=P("text"), size=13, weight=ft.FontWeight.BOLD)
                )
                for row in page_rows[1:]:
                    report_viewer_col.controls.append(
                        ft.Text(" | ".join(str(x) for x in row[1:]), color=P("text"), size=11)
                    )
            else:
                report_viewer_col.controls.append(
                    ft.Text("Slide View", color=P("text"), size=13, weight=ft.FontWeight.BOLD)
                )
                report_viewer_col.controls.append(
                    ft.Text("Cover + Highlights preview", color=P("muted"), size=11)
                )
                for row in page_rows[1:]:
                    report_viewer_col.controls.append(
                        ft.Text(f"- {' | '.join(str(x) for x in row[1:4])}", color=P("text"), size=11)
                    )

            for dt, kind, msg, _actor_uid in filtered_events[:40]:
                timeline.controls.append(
                    ft.Text(
                        f"{dt.strftime('%Y-%m-%d %H:%M') if dt else '—'}  |  {kind}  |  {msg}",
                        color=P("text"),
                        size=11,
                    )
                )
            if not timeline.controls:
                timeline.controls.append(ft.Text("No activity found for selected filter.", color=P("muted"), size=12))

            for r in filtered_transfers[:30]:
                d = format_datetime_for_auth(r.created_at, auth, "%Y-%m-%d %H:%M", "—")
                direction = "OUT" if int(r.from_organization_id or 0) == int(oid) else "IN"
                transfers_col.controls.append(
                    ft.Text(
                        f"{d}  |  {direction}  |  {(r.status or '—').title()}  |  Transfer #{r.id}",
                        color=P("text"),
                        size=11,
                    )
                )
            if not transfers_col.controls:
                transfers_col.controls.append(ft.Text("No transfer reports found for selected filter.", color=P("muted"), size=12))

            for dt, area, decision, approver, subject, _actor_uid in filtered_audits[:60]:
                audit_col.controls.append(
                    ft.Text(
                        f"{dt.strftime('%Y-%m-%d %H:%M') if dt else '—'}  |  {area}  |  {decision}  |  user #{approver or '—'}  |  {subject}",
                        color=P("text"),
                        size=11,
                    )
                )
            if not audit_col.controls:
                audit_col.controls.append(ft.Text("No approval audit entries found for selected filter.", color=P("muted"), size=12))

        def _refresh_filter_buttons():
            range_btns.controls.clear()
            module_btns.controls.clear()
            for k, lbl in range_labels.items():
                active = filter_state["range"] == k
                range_btns.controls.append(
                    ft.OutlinedButton(
                        lbl,
                        on_click=lambda e, kk=k: _set_range(kk),
                        style=ft.ButtonStyle(
                            bgcolor=P("primary") if active else P("surface"),
                            color=P("white") if active else P("text"),
                            side=ft.BorderSide(1, P("primary") if active else P("border")),
                        ),
                    )
                )
            for k, lbl in module_labels.items():
                active = filter_state["module"] == k
                module_btns.controls.append(
                    ft.OutlinedButton(
                        lbl,
                        on_click=lambda e, kk=k: _set_module(kk),
                        style=ft.ButtonStyle(
                            bgcolor=P("primary") if active else P("surface"),
                            color=P("white") if active else P("text"),
                            side=ft.BorderSide(1, P("primary") if active else P("border")),
                        ),
                    )
                )

        def _set_range(key: str):
            filter_state["range"] = key
            viewer_state["page"] = 1
            _refresh_filter_buttons()
            _render_reports()
            page.update()

        def _set_module(key: str):
            filter_state["module"] = key
            viewer_state["page"] = 1
            _refresh_filter_buttons()
            _render_reports()
            page.update()

        def _set_dept(key: str):
            if not is_admin:
                return
            filter_state["dept"] = _normalize_dept_scope(key)
            viewer_state["page"] = 1
            _refresh_module_labels()
            category_dd.options = [ft.DropdownOption(key=k, text=v) for k, v in module_labels.items()]
            category_dd.value = filter_state["module"]
            _refresh_filter_buttons()
            _render_reports()
            page.update()

        def _set_format(key: str):
            k = (key or "").strip().lower()
            filter_state["format"] = k if k in ("word", "excel", "powerpoint", "csv", "json") else "excel"
            viewer_state["page"] = 1
            _render_reports()
            page.update()

        def _set_preview_rows(key: str):
            try:
                val = int(key)
            except Exception:
                val = 10
            preview_state["rows"] = val if val in (10, 25, 50) else 10
            viewer_state["page"] = 1
            _render_reports()
            page.update()

        def _viewer_prev():
            if viewer_state["page"] > 1:
                viewer_state["page"] -= 1
                _render_reports()
                page.update()

        def _viewer_next():
            if viewer_state["page"] < viewer_state["total_pages"]:
                viewer_state["page"] += 1
                _render_reports()
                page.update()

        category_dd = themed_dropdown(
            label="Report type",
            value=filter_state["module"],
            options=[ft.DropdownOption(key=k, text=v) for k, v in module_labels.items()],
            on_select=lambda e: _set_module(e.control.value),
            width=220,
            dense=True,
        )
        format_dd = themed_dropdown(
            label="Format",
            value=filter_state["format"],
            options=[
                ft.DropdownOption(key="word", text="Word (.docx)"),
                ft.DropdownOption(key="excel", text="Excel (.xlsx)"),
                ft.DropdownOption(key="powerpoint", text="PowerPoint (.pptx)"),
                ft.DropdownOption(key="csv", text="CSV (.csv)"),
                ft.DropdownOption(key="json", text="JSON (.json)"),
            ],
            on_select=lambda e: _set_format(e.control.value),
            width=200,
            dense=True,
        )
        preview_rows_dd = themed_dropdown(
            label="Preview rows",
            value=str(preview_state["rows"]),
            options=[
                ft.DropdownOption(key="10", text="10"),
                ft.DropdownOption(key="25", text="25"),
                ft.DropdownOption(key="50", text="50"),
            ],
            on_select=lambda e: _set_preview_rows(e.control.value),
            width=150,
            dense=True,
        )
        preset_name_f = field("Preset name", "e.g. Weekly Executive Snapshot", expand=False, width=280)
        preset_dd = themed_dropdown(label="Saved presets", options=[], width=260, dense=True)

        def _preset_path() -> str:
            os.makedirs("uploads", exist_ok=True)
            return os.path.join("uploads", f"report_presets_org_{oid}.json")

        def _load_presets() -> list[dict]:
            p = _preset_path()
            if not os.path.exists(p):
                return []
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f) or []
                return data if isinstance(data, list) else []
            except Exception:
                return []

        def _save_presets(items: list[dict]) -> None:
            with open(_preset_path(), "w", encoding="utf-8") as f:
                json.dump(items, f, indent=2)

        def _refresh_preset_dd():
            items = _load_presets()
            preset_dd.options = [
                ft.DropdownOption(key=str(p.get("id")), text=str(p.get("name", f"Preset #{p.get('id')}")))
                for p in items
            ]
            if preset_dd.options and not preset_dd.value:
                preset_dd.value = preset_dd.options[0].key

        def _save_preset(_=None):
            err_t.value = ""
            ok_t.value = ""
            name = (preset_name_f.value or "").strip()
            if not name:
                err_t.value = "Preset name is required."
                page.update()
                return
            items = _load_presets()
            existing = next((p for p in items if str(p.get("name", "")).strip().lower() == name.lower()), None)
            payload = {
                "name": name,
                "module": filter_state["module"],
                "range": filter_state["range"],
                "format": filter_state["format"],
                "dept": filter_state["dept"],
                "updated_at": datetime.now().isoformat(),
            }
            if existing:
                existing.update(payload)
                ok_t.value = "Preset updated."
            else:
                payload["id"] = max([int(p.get("id", 0) or 0) for p in items] + [0]) + 1
                items.append(payload)
                ok_t.value = "Preset saved."
            _save_presets(items)
            preset_name_f.value = ""
            _refresh_preset_dd()
            page.update()

        def _apply_preset(_=None):
            err_t.value = ""
            ok_t.value = ""
            if not preset_dd.value:
                err_t.value = "Select a preset."
                page.update()
                return
            items = _load_presets()
            row = next((p for p in items if str(p.get("id")) == str(preset_dd.value)), None)
            if not row:
                err_t.value = "Preset not found."
                page.update()
                return
            filter_state["module"] = str(row.get("module") or "all")
            filter_state["range"] = str(row.get("range") or "30d")
            filter_state["format"] = str(row.get("format") or "excel")
            filter_state["dept"] = _normalize_dept_scope(str(row.get("dept") or row.get("dept_scope") or "all"))
            dept_dd.value = filter_state["dept"]
            _refresh_module_labels()
            if filter_state["module"] not in module_labels:
                filter_state["module"] = "all"
            category_dd.value = filter_state["module"]
            format_dd.value = filter_state["format"]
            _refresh_filter_buttons()
            _render_reports()
            ok_t.value = f"Applied preset: {row.get('name', 'Preset')}"
            page.update()

        def _delete_preset(_=None):
            err_t.value = ""
            ok_t.value = ""
            if not preset_dd.value:
                err_t.value = "Select a preset to delete."
                page.update()
                return
            items = _load_presets()
            new_items = [p for p in items if str(p.get("id")) != str(preset_dd.value)]
            if len(new_items) == len(items):
                err_t.value = "Preset not found."
                page.update()
                return
            _save_presets(new_items)
            preset_dd.value = None
            _refresh_preset_dd()
            ok_t.value = "Preset deleted."
            page.update()

        def _report_rows():
            return _business_rows_from_analytics(_business_analytics_rows())

        def _export_docx_bytes(rows: list[list[str]]) -> bytes:
            try:
                from docx import Document
            except Exception as ex:
                raise RuntimeError("Word export requires python-docx. Install dependencies and retry.") from ex
            doc = Document()
            doc.add_heading("Business Report", level=1)
            doc.add_paragraph(
                f"Workspace: {workspace_report_label}  |  Category: {module_labels.get(filter_state['module'], 'All Modules')}  |  "
                f"Range: {range_labels.get(filter_state['range'], 'Last 30d')}  |  Department: { _dept_label(filter_state['dept']) }  |  "
                f"Generated: {format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)})"
            )
            table = doc.add_table(rows=1, cols=len(rows[0]) if rows else 6)
            table.style = "Light Grid Accent 1"
            for i, h in enumerate(rows[0]):
                table.rows[0].cells[i].text = h.title()
            for row in rows[1:]:
                cells = table.add_row().cells
                for i, v in enumerate(row):
                    cells[i].text = str(v)
            bio = BytesIO()
            doc.save(bio)
            return bio.getvalue()

        def _export_xlsx_bytes(rows: list[list[str]]) -> bytes:
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
                from openpyxl.utils import get_column_letter
                import re
            except Exception as ex:
                raise RuntimeError("Excel export requires openpyxl. Install dependencies and retry.") from ex
            wb = Workbook()
            ws = wb.active
            ws.title = "Business Report"
            total_cols = max(len(rows[0]) if rows else 1, 6)
            last_col = get_column_letter(total_cols)
            table_start = 9

            ws.merge_cells(f"A1:{last_col}1")
            ws["A1"] = "Business Operations Report"
            ws["A1"].font = Font(bold=True, size=16, color="FFFFFF")
            ws["A1"].fill = PatternFill("solid", fgColor="1F4E78")
            ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
            ws.row_dimensions[1].height = 26

            meta = [
                ("Workspace", workspace_report_label),
                ("Category", module_labels.get(filter_state["module"], "All Modules")),
                ("Department", _dept_label(filter_state["dept"])),
                ("Date range", range_labels.get(filter_state["range"], "Last 30d")),
                ("Generated at", f"{format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)})"),
            ]
            for idx, (k, v) in enumerate(meta, start=3):
                ws[f"A{idx}"] = k
                ws[f"B{idx}"] = v
                ws[f"A{idx}"].font = Font(bold=True, color="1F2937")
                ws[f"A{idx}"].fill = PatternFill("solid", fgColor="EAF2FB")

            for r_i, r in enumerate(rows, start=table_start):
                ws.append(r)
                if r_i == table_start:
                    for c in range(1, len(r) + 1):
                        cell = ws.cell(r_i, c)
                        cell.font = Font(bold=True, color="FFFFFF")
                        cell.fill = PatternFill("solid", fgColor="334155")
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                elif (r_i - table_start) % 2 == 1:
                    for c in range(1, len(r) + 1):
                        ws.cell(r_i, c).fill = PatternFill("solid", fgColor="F8FAFC")

            thin = Side(style="thin", color="D1D5DB")
            for row in ws.iter_rows(min_row=table_start, max_row=ws.max_row, min_col=1, max_col=total_cols):
                for cell in row:
                    cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)

            headers = [str(h).strip().lower() for h in (rows[0] if rows else [])]
            numeric_hint = ("amount", "total", "value", "qty", "quantity", "count", "balance", "debit", "credit", "revenue", "expense", "net", "stock")
            date_hint = ("timestamp", "date", "time", "created", "updated", "posted", "due", "period")
            currency_hint = ("amount", "total", "value", "balance", "debit", "credit", "revenue", "expense", "net", "cost", "price", "salary", "payroll")
            currency_cols = {
                idx for idx, h in enumerate(headers, start=1)
                if any(k in h for k in currency_hint)
            }
            date_cols = {
                idx for idx, h in enumerate(headers, start=1)
                if any(k in h for k in date_hint)
            }
            cur_txt = str(getattr(getattr(auth, "current_profile", None), "currency", "") or "").strip()
            currency_fmt = f'"{cur_txt}"#,##0.00' if cur_txt else "#,##0.00"

            def _to_number(v):
                if isinstance(v, (int, float)):
                    return float(v)
                if not isinstance(v, str):
                    return None
                s = v.strip()
                if not s:
                    return None
                neg = s.startswith("(") and s.endswith(")")
                s = s.strip("()")
                if cur_txt:
                    s = s.replace(cur_txt, "")
                s = s.replace(",", "").replace(" ", "")
                s = re.sub(r"[^0-9.\-]", "", s)
                if not s or s in {"-", ".", "-."}:
                    return None
                try:
                    n = float(s)
                    return -n if neg else n
                except Exception:
                    return None

            def _to_datetime(v):
                if isinstance(v, datetime):
                    return v
                if isinstance(v, date):
                    return v
                if not isinstance(v, str):
                    return None
                s = v.strip()
                if not s:
                    return None
                s = s.replace("T", " ")
                for candidate in (s, s[:19], s[:16], s[:10]):
                    try:
                        if len(candidate) <= 10:
                            return date.fromisoformat(candidate)
                        return datetime.fromisoformat(candidate)
                    except Exception:
                        continue
                return None

            for col_idx in date_cols:
                for r_i in range(table_start + 1, ws.max_row + 1):
                    cell = ws.cell(r_i, col_idx)
                    dt = _to_datetime(cell.value)
                    if dt is None:
                        continue
                    cell.value = dt
                    if isinstance(dt, datetime):
                        cell.number_format = "yyyy-mm-dd hh:mm"
                    else:
                        cell.number_format = "yyyy-mm-dd"
                    cell.alignment = Alignment(horizontal="center", vertical="top")

            for col_idx, h in enumerate(headers, start=1):
                if any(k in h for k in numeric_hint):
                    for r_i in range(table_start + 1, ws.max_row + 1):
                        cell = ws.cell(r_i, col_idx)
                        n = _to_number(cell.value)
                        if n is not None:
                            cell.value = n
                            if col_idx in currency_cols:
                                cell.number_format = currency_fmt
                            elif abs(n - round(n)) < 1e-9:
                                cell.number_format = "#,##0"
                            else:
                                cell.number_format = "#,##0.00"
                        cell.alignment = Alignment(horizontal="right", vertical="top")

            numeric_cols = {
                idx for idx, h in enumerate(headers, start=1)
                if any(k in h for k in numeric_hint)
            }
            text_cols = set(range(1, total_cols + 1)) - numeric_cols - date_cols
            col_width: dict[int, float] = {}
            for c in range(1, total_cols + 1):
                max_len = 10
                for r_i in range(1, ws.max_row + 1):
                    v = ws.cell(r_i, c).value
                    if v is None:
                        continue
                    max_len = max(max_len, len(str(v)))
                if c in date_cols:
                    width = 20
                elif c in numeric_cols:
                    width = min(max(max_len + 2, 12), 18)
                else:
                    width = min(max(max_len + 2, 14), 60)
                col_width[c] = width
                ws.column_dimensions[get_column_letter(c)].width = width

            # Elastic text wrapping and row heights so long detail fields remain visible.
            for r_i in range(table_start + 1, ws.max_row + 1):
                max_lines = 1
                for c in text_cols:
                    cell = ws.cell(r_i, c)
                    if cell.value is None:
                        continue
                    txt = str(cell.value)
                    width = max(int(col_width.get(c, 20)) - 2, 8)
                    lines = max(1, (len(txt) + width - 1) // width)
                    if lines > 1:
                        cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
                    max_lines = max(max_lines, lines)
                if max_lines > 1:
                    ws.row_dimensions[r_i].height = min(18 * max_lines, 140)

            ws.freeze_panes = f"A{table_start + 1}"
            if ws.max_row > table_start:
                ws.auto_filter.ref = f"A{table_start}:{get_column_letter(len(rows[0]))}{ws.max_row}"
            bio = BytesIO()
            wb.save(bio)
            return bio.getvalue()

        def _export_pptx_bytes(rows: list[list[str]]) -> bytes:
            try:
                from pptx import Presentation
                from pptx.util import Inches, Pt
            except Exception as ex:
                raise RuntimeError("PowerPoint export requires python-pptx. Install dependencies and retry.") from ex
            prs = Presentation()
            slide = prs.slides.add_slide(prs.slide_layouts[5])
            slide.shapes.title.text = "Business Report"
            box = slide.shapes.add_textbox(Inches(0.6), Inches(1.2), Inches(12.0), Inches(0.8))
            box.text_frame.text = (
                f"Workspace: {workspace_report_label} | "
                f"Category: {module_labels.get(filter_state['module'], 'All Modules')} | "
                f"Range: {range_labels.get(filter_state['range'], 'Last 30d')} | "
                f"Department: {_dept_label(filter_state['dept'])} | "
                f"Generated: {format_now(auth, '%Y-%m-%d %H:%M')} ({timezone_label(auth)})"
            )
            body = prs.slides.add_slide(prs.slide_layouts[5])
            body.shapes.title.text = "Highlights"
            tbox = body.shapes.add_textbox(Inches(0.6), Inches(1.1), Inches(12.0), Inches(5.7))
            tf = tbox.text_frame
            tf.word_wrap = True
            preview = rows[1:21]
            if not preview:
                tf.text = "No records for selected filter."
            else:
                tf.text = "Top records:"
                for row in preview:
                    p = tf.add_paragraph()
                    p.text = " | ".join(str(x) for x in row[1:])
                    p.font.size = Pt(12)
            bio = BytesIO()
            prs.save(bio)
            return bio.getvalue()

        async def _export_report(_):
            err_t.value = ""
            ok_t.value = ""
            rows = _report_rows()
            analytics_rows = _business_analytics_rows()
            summary = _business_analytics_summary(analytics_rows)
            fmt = (filter_state["format"] or "excel").strip().lower()
            try:
                if fmt == "word":
                    data = _export_docx_bytes(rows)
                    ext = ".docx"
                    title = "Export Business Report (Word)"
                elif fmt == "powerpoint":
                    data = _export_pptx_bytes(rows)
                    ext = ".pptx"
                    title = "Export Business Report (PowerPoint)"
                elif fmt == "csv":
                    data = analytics_rows_to_csv_bytes(analytics_rows)
                    ext = ".csv"
                    title = "Export Business Report (CSV)"
                elif fmt == "json":
                    metadata = build_report_metadata(
                        auth,
                        report_family="business",
                        report_type=str(filter_state["module"] or "all"),
                        report_name="Business Report",
                        export_format=fmt,
                        filters={
                            "module": filter_state["module"],
                            "range": filter_state["range"],
                            "department": filter_state["dept"],
                        },
                        department_name=_dept_label(filter_state["dept"]),
                    )
                    data = analytics_run_to_json_bytes(metadata, analytics_rows)
                    ext = ".json"
                    title = "Export Business Report (JSON)"
                else:
                    data = _export_xlsx_bytes(rows)
                    ext = ".xlsx"
                    title = "Export Business Report (Excel)"
            except Exception as ex:
                err_t.value = str(ex)
                page.update()
                return

            fname = build_export_file_name("business", str(filter_state["module"] or "all"), ext)
            if save_file_needs_src_bytes(page):
                await ft.FilePicker().save_file(dialog_title=title, file_name=fname, src_bytes=data)
                ok_t.value = f"Report exported ({ext})."
                reporting_svc.persist_report(
                    build_report_metadata(
                        auth,
                        report_family="business",
                        report_type=str(filter_state["module"] or "all"),
                        report_name="Business Report",
                        export_format=fmt,
                        filters={
                            "module": filter_state["module"],
                            "range": filter_state["range"],
                            "department": filter_state["dept"],
                        },
                        department_name=_dept_label(filter_state["dept"]),
                        file_name=fname,
                    ),
                    analytics_rows,
                    file_name=fname,
                    summary=summary,
                )
                page.update()
                return
            path = await ft.FilePicker().save_file(dialog_title=title, file_name=fname)
            if not path:
                return
            if not path.lower().endswith(ext):
                path = f"{path}{ext}"
            with open(path, "wb") as fh:
                fh.write(data)
            ok_t.value = f"Report exported to {path}"
            reporting_svc.persist_report(
                build_report_metadata(
                    auth,
                    report_family="business",
                    report_type=str(filter_state["module"] or "all"),
                    report_name="Business Report",
                    export_format=fmt,
                    filters={
                        "module": filter_state["module"],
                        "range": filter_state["range"],
                        "department": filter_state["dept"],
                    },
                    department_name=_dept_label(filter_state["dept"]),
                    file_name=os.path.basename(path),
                ),
                analytics_rows,
                file_name=os.path.basename(path),
                summary=summary,
            )
            page.update()

        async def _run_smoke_test(_):
            err_t.value = ""
            ok_t.value = ""
            rows = _report_rows()
            if len(rows) <= 1:
                err_t.value = "Smoke test needs at least one record in the selected scope/filter."
                page.update()
                return
            results = []
            try:
                docx_bytes = _export_docx_bytes(rows)
                results.append(("word", len(docx_bytes)))
            except Exception as ex:
                err_t.value = f"Word smoke test failed: {ex}"
                page.update()
                return
            try:
                xlsx_bytes = _export_xlsx_bytes(rows)
                results.append(("excel", len(xlsx_bytes)))
            except Exception as ex:
                err_t.value = f"Excel smoke test failed: {ex}"
                page.update()
                return
            try:
                pptx_bytes = _export_pptx_bytes(rows)
                results.append(("powerpoint", len(pptx_bytes)))
            except Exception as ex:
                err_t.value = f"PowerPoint smoke test failed: {ex}"
                page.update()
                return
            if any(size <= 0 for _, size in results):
                err_t.value = "Smoke test failed: one or more exports generated empty output."
            else:
                details = ", ".join(f"{name}:{size}b" for name, size in results)
                ok_t.value = f"Smoke test passed ({len(rows)-1} records) -> {details}"
            page.update()

        async def _print_preview_async():
            err_t.value = ""
            ok_t.value = ""
            rows = _report_rows()
            if len(rows) <= 1:
                err_t.value = "Nothing to print for selected scope/filter."
                page.update()
                return
            fmt = (filter_state["format"] or "excel").strip().lower()
            body_rows = "\n".join(
                "<tr>"
                + "".join(f"<td>{html_escape(str(c))}</td>" for c in row)
                + "</tr>"
                for row in rows[1 : preview_state["rows"] + 1]
            )
            cat_lbl = html_escape(str(module_labels.get(filter_state["module"], "All Modules")))
            dept_lbl = html_escape(str(_dept_label(filter_state["dept"])))
            range_lbl = html_escape(str(range_labels.get(filter_state["range"], "Last 30d")))
            gen_lbl = html_escape(
                f'{format_now(auth, "%Y-%m-%d %H:%M")} ({timezone_label(auth)})'
            )
            ws_lbl = html_escape(str(workspace_report_label))
            html = f"""<!doctype html>
<html><head><meta charset='utf-8'><title>Business Report</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 20px; }}
h1 {{ margin: 0 0 8px 0; font-size: 18px; }}
.meta {{ color: #555; font-size: 12px; margin-bottom: 12px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
th,td {{ border: 1px solid #cbd5e1; padding: 6px; text-align: left; vertical-align: top; }}
th {{ background: #f1f5f9; }}
</style></head><body>
<h1>Business Report ({html_escape(fmt.upper())})</h1>
<div class='meta'>
Workspace: {ws_lbl} |
Category: {cat_lbl} |
Department: {dept_lbl} |
Range: {range_lbl} |
Generated: {gen_lbl}
</div>
<table>
<thead><tr>{"".join(f"<th>{html_escape(str(h))}</th>" for h in rows[0])}</tr></thead>
<tbody>{body_rows}</tbody>
</table>
<script>window.print();</script>
</body></html>"""
            try:
                await launch_html_print_window(page, html)
                ok_t.value = "Print window opened — use your browser’s print dialog if needed."
            except Exception as ex:
                err_t.value = f"Print failed: {ex}"
            page.update()

        def _reload(_):
            _render_reports()
            page.update()

        _refresh_filter_buttons()
        _refresh_module_labels()
        category_dd.options = [ft.DropdownOption(key=k, text=v) for k, v in module_labels.items()]
        category_dd.value = filter_state["module"]
        _refresh_preset_dd()
        _render_reports()

        reports_panel_width = 980

        filters_panel = panel(
            ft.Column(
                [
                    ft.Row([
                        status_badge("Pending Discounts", str(discounts_pending), AMBER),
                        status_badge("Pending Transfers", str(xfer_pending_in), BLUE),
                        status_badge("Pending Claims", str(claims_pending), RED),
                        status_badge("Pending Leaves", str(leaves_pending), GREEN),
                    ], spacing=8, wrap=False, scroll=ft.ScrollMode.AUTO),
                    ft.Row([
                        ft.Text("Date Range", color=P("muted"), size=11, width=90),
                        range_btns,
                    ], spacing=8, wrap=False, scroll=ft.ScrollMode.AUTO),
                    ft.Row([
                        ft.Text("Module", color=P("muted"), size=11, width=90),
                        module_btns,
                    ], spacing=8, wrap=False, scroll=ft.ScrollMode.AUTO),
                    ft.Row([
                        dept_dd,
                        category_dd,
                        format_dd,
                        preview_rows_dd,
                    ], spacing=8, wrap=False, scroll=ft.ScrollMode.AUTO),
                ],
                spacing=8,
                tight=True,
            ),
            padding=10,
            radius=10,
        )
        filters_panel.width = reports_panel_width

        preset_panel = panel(
            ft.Column(
                [
                    ft.Row([
                        preset_name_f,
                        ft.OutlinedButton("Save Preset", icon=ft.Icons.BOOKMARK_ADD_OUTLINED, on_click=_save_preset),
                    ], spacing=8, wrap=False, scroll=ft.ScrollMode.AUTO),
                    ft.Row([
                        preset_dd,
                        ft.OutlinedButton("Apply Preset", icon=ft.Icons.PLAYLIST_ADD_CHECK_CIRCLE_OUTLINED, on_click=_apply_preset),
                        ft.OutlinedButton("Delete Preset", icon=ft.Icons.DELETE_OUTLINE, on_click=_delete_preset),
                    ], spacing=8, wrap=False, scroll=ft.ScrollMode.AUTO),
                    ft.Row([
                        ft.Button(
                            "Generate Report",
                            icon=ft.Icons.DOWNLOAD_OUTLINED,
                            on_click=lambda e: page.run_task(_export_report, e),
                            style=ft.ButtonStyle(bgcolor=PRIMARY, color=WHITE),
                        ),
                        ft.OutlinedButton(
                            "Run Smoke Test",
                            icon=ft.Icons.FACT_CHECK_OUTLINED,
                            on_click=lambda e: page.run_task(_run_smoke_test, e),
                        ),
                        ft.OutlinedButton(
                            "Print",
                            icon=ft.Icons.PRINT_OUTLINED,
                            on_click=lambda _: page.run_task(_print_preview_async),
                        ),
                        ft.OutlinedButton("Reload", on_click=_reload),
                        err_t,
                        ok_t,
                    ], spacing=8, wrap=False, scroll=ft.ScrollMode.AUTO, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ],
                spacing=8,
                tight=True,
            ),
            padding=10,
            radius=10,
        )
        preset_panel.width = reports_panel_width

        # Reports tab: only filter controls + preset/export actions (no diagnostics header block).
        content.controls += [
            ft.Column([filters_panel, preset_panel], spacing=6, tight=True),
        ]

    # ── Router ────────────────────────────────────────────────────────────────
    def _safe_tab_render(tab_name: str, fn):
        try:
            fn()
        except Exception as ex:
            content.controls.clear()
            content.controls += [
                panel(
                    ft.Column(
                        [
                            ft.Text(
                                f"{tab_name} failed to render",
                                color=RED,
                                size=16,
                                weight=ft.FontWeight.W_600,
                            ),
                            ft.Text(str(ex), color=P("muted"), size=12),
                        ],
                        spacing=8,
                    ),
                    padding=14,
                    radius=10,
                )
            ]

    def load():
        t = active_tab[0]
        if t == "profile":   _safe_tab_render("Workspace Profile", show_profile)
        elif t == "logo":    _safe_tab_render("Company Logo", show_logo)
        elif t == "business": _safe_tab_render("Business Details", show_business)
        elif t == "branding":_safe_tab_render("Branding Studio", show_branding)
        elif t == "users":   _safe_tab_render("User Management", show_users)
        elif t == "limits":  _safe_tab_render("Expense Limits", show_limits)
        elif t == "routing": _safe_tab_render("Claim Routing", show_routing)
        elif t == "reports": _safe_tab_render("Business Reports", show_reports)
        elif t == "security":_safe_tab_render("Security", show_security)

    build_tabs(); load()

    if report_only and not show_header:
        return ft.Column([
            content,
        ], spacing=14, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    if report_only:
        return ft.Column([
            page_header(header_title, header_subtitle),
            divider(),
            content,
        ], spacing=14, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    return ft.Container(
        expand=False,
        alignment=ft.Alignment.TOP_LEFT,
        content=ft.Column([
            page_header(header_title, header_subtitle),
            divider(),
            ft.Container(
                content=tabs_row,
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=12,
                expand=False,
            ),
            content,
        ], spacing=14, tight=True, expand=False,
           horizontal_alignment=ft.CrossAxisAlignment.START),
    )
