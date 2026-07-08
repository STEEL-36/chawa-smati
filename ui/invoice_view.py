import flet as ft
from services.services import InvoiceService, InventoryService
from ui.theme import (
    field, section_title, btn_primary, status_badge, P,
    themed_dropdown, date_field, panel, RADIUS_MD,
)
from ui.flet_files import pick_needs_file_bytes, save_file_to_user
from ui.pagination_controls import pagination_row
from utils.storage import resolve_stored_path
from utils.app_branding import APP_NAME, resolve_ui_logo_url
from services.job_service import JobService
import os
from pathlib import Path
from datetime import date
from models.models import Invoice, InvoiceLine


def build_invoices(inv_svc: InvoiceService,
                   prod_svc: InventoryService,
                   auth,
                   page: ft.Page,
                   currency_symbol="$",
                   business_name=APP_NAME,
                   invoice_branding: dict | None = None,
                   logo_svc=None) -> ft.Control:

    current   = [None]
    view_mode = ["list"]  # "list" | "detail"
    list_col  = ft.Column(spacing=5, tight=True)
    inv_list_page = [1]
    # Scroll is owned by app shell ListView; avoid nested expand fights (grey slab).
    invoice_body = ft.Column(
        spacing=14,
        tight=True,
        expand=False,
        horizontal_alignment=ft.CrossAxisAlignment.START,
    )
    lines_col = ft.Column(spacing=5, tight=True, expand=False)
    pending_pdf = {"inv": None, "mode": "download"}
    draft_lines: list[dict] = []

    # Form fields — fixed widths; expand=True inside ListView steals height on web.
    f_cust  = field("Customer Name", "e.g. John Doe", expand=False, width=260)
    f_email = field("Email",         "john@email.com",
                    keyboard=ft.KeyboardType.EMAIL, expand=False, width=260)
    f_addr  = field("Address",       "123 Main St", expand=False, width=260)
    f_due   = date_field(page, "Due Date", optional=True)
    default_due_days = int(
        getattr(getattr(auth, "current_profile", None), "default_invoice_due_days", 30) or 30
    )
    due_hint_t = ft.Text(
        f"Leave blank to auto-apply workspace policy (+{default_due_days} days).",
        color=P("muted"),
        size=11,
    )
    default_vat = float(
        getattr(getattr(auth, "current_profile", None), "vat_percent", 16) or 16
    )
    f_vat   = field("VAT %", str(int(default_vat) if default_vat == int(default_vat) else default_vat),
                    keyboard=ft.KeyboardType.NUMBER,
                    value=str(int(default_vat) if default_vat == int(default_vat) else default_vat),
                    expand=False)
    f_vat.width = 100
    sw_include_vat = ft.Switch(
        label="Include VAT",
        value=default_vat > 0,
        active_color=P("primary"),
    )
    f_discount = field("Discount %", "0",
                       keyboard=ft.KeyboardType.NUMBER,
                       value="0", expand=False)
    f_discount.width = 100
    sw_draft_vat = ft.Switch(
        label="Include VAT",
        value=default_vat > 0,
        active_color=P("primary"),
    )
    f_draft_vat = field("VAT %", str(int(default_vat) if default_vat == int(default_vat) else default_vat),
                        keyboard=ft.KeyboardType.NUMBER,
                        value=str(int(default_vat) if default_vat == int(default_vat) else default_vat),
                        expand=False)
    f_draft_vat.width = 100
    f_draft_discount = field("Discount %", "0",
                               keyboard=ft.KeyboardType.NUMBER,
                               value="0", expand=False)
    f_draft_discount.width = 100
    form_status_t = ft.Text("", size=13, color=P("green"))
    detail_status_t = ft.Text("", size=13, color=P("green"))
    pdf_stored_t = ft.Text("", color=P("muted"), size=11, visible=False)
    f_notes = ft.TextField(
        label="Notes",
        hint_text="Payment details, bank account, terms (also shown on PDF)...",
        color=P("text"), bgcolor=P("accent"),
        border_color=P("border"), focused_border_color=P("green"),
        border_radius=10, multiline=True,
        min_lines=2, max_lines=2,
        expand=False, fit_parent_size=True,
        keyboard_type=ft.KeyboardType.MULTILINE,
    )
    notes_wrap = ft.Container(
        content=f_notes,
        height=88,
        alignment=ft.Alignment.TOP_LEFT,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )

    # Create-form line picker (separate from detail controls)
    form_lines_col = ft.Column(spacing=4, tight=True)
    form_prod_dd = themed_dropdown(
        label="Item / service",
        options=[],
        color=P("text"),
        text_style=ft.TextStyle(color=P("text")),
        label_style=ft.TextStyle(color=P("label")),
        menu_style=ft.MenuStyle(
            bgcolor=P("surface"),
            side=ft.BorderSide(1, P("border")),
        ),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        width=280,
    )
    form_item_search = field("Search catalog", "Type to filter items...", expand=False)
    form_item_search.width = 220
    form_line_hint = ft.Text("", color=P("muted"), size=11)
    form_f_qty = field("Qty", "1", keyboard=ft.KeyboardType.NUMBER, expand=False)
    form_f_qty.width = 72
    form_f_price = field("Rate", "", keyboard=ft.KeyboardType.NUMBER, expand=False)
    form_f_price.width = 110
    form_f_desc = field("Description", "Optional line note", expand=False)
    form_line_err = ft.Text("", color=P("red"), size=12)
    form_sub_t = ft.Text(f"Subtotal: {currency_symbol}0.00", color=P("muted"), size=13)
    form_disc_t = ft.Text("", color=P("muted"), size=13, visible=False)
    form_vat_t = ft.Text("", color=P("muted"), size=13, visible=False)
    form_total_t = ft.Text(
        f"Total: {currency_symbol}0.00",
        color=P("green"), size=16, weight=ft.FontWeight.BOLD,
    )

    # Detail-view line fields
    prod_dd  = themed_dropdown(
        label="Product (catalog price)",
        options=[],
        color=P("text"),
        text_style=ft.TextStyle(color=P("text")),
        label_style=ft.TextStyle(color=P("label")),
        menu_style=ft.MenuStyle(
            bgcolor=P("surface"),
            side=ft.BorderSide(1, P("border")),
        ),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        width=280,
    )
    line_price_hint = ft.Text("", color=P("muted"), size=11)
    f_line_qty   = field("Qty", "1",
                         keyboard=ft.KeyboardType.NUMBER,
                         expand=False)
    f_line_qty.width = 80
    f_line_price = field("Unit price", "",
                         keyboard=ft.KeyboardType.NUMBER,
                         expand=False)
    f_line_price.width = 130
    f_line_desc  = field("Description (optional)", expand=False)
    line_err     = ft.Text("", color=P("red"), size=12)

    # Totals
    sub_t   = ft.Text(f"Subtotal: {currency_symbol}0.00", color=P("muted"), size=13)
    disc_t  = ft.Text("", color=P("muted"), size=13, visible=False)
    vat_t   = ft.Text(f"VAT: {currency_symbol}0.00",       color=P("muted"), size=13)
    total_t = ft.Text(f"TOTAL: {currency_symbol}0.00",     color=P("green"), size=16,
                       weight=ft.FontWeight.BOLD)

    def refresh_product_options(search_query: str = ""):
        products = prod_svc.search_products(search_query, limit=80)
        opts = [
            ft.DropdownOption(
                key=str(p.id),
                text=f"{p.name}  •  {currency_symbol}{p.price:,.2f}",
                style=ft.ButtonStyle(color=P("text")),
            )
            for p in products
        ]
        prod_dd.options = opts
        form_prod_dd.options = opts

    def on_form_prod_select(_):
        if not form_prod_dd.value:
            form_line_hint.value = ""
            return
        try:
            prod = prod_svc.get_by_id(int(form_prod_dd.value))
            form_f_price.value = f"{prod.price:.2f}"
            stock_note = f"  |  Stock: {prod.stock}"
            if prod.is_low_stock:
                stock_note += " (low)"
            form_line_hint.value = (
                f"Catalog rate: {currency_symbol}{prod.price:,.2f}{stock_note}"
            )
        except Exception:
            form_line_hint.value = ""
        page.update()

    def on_form_search(_):
        refresh_product_options(form_item_search.value)
        page.update()

    def on_prod_select(_):
        if not prod_dd.value:
            line_price_hint.value = ""
            return
        try:
            prod = prod_svc.get_by_id(int(prod_dd.value))
            f_line_price.value = f"{prod.price:.2f}"
            stock_note = f"  |  Stock: {prod.stock}"
            if prod.is_low_stock:
                stock_note += " (low)"
            line_price_hint.value = (
                f"Catalog price: {currency_symbol}{prod.price:,.2f}{stock_note}"
            )
        except Exception:
            line_price_hint.value = ""
        page.update()

    prod_dd.on_select = on_prod_select
    form_prod_dd.on_select = on_form_prod_select
    form_item_search.on_change = on_form_search
    refresh_product_options()

    def _preview_invoice() -> Invoice:
        lines = [
            InvoiceLine(
                product_id=d["product_id"],
                product_name=d["product_name"],
                quantity=d["quantity"],
                unit_price=d["unit_price"],
                description=d.get("description", ""),
            )
            for d in draft_lines
        ]
        try:
            vat = float(f_vat.value or 0) if sw_include_vat.value else 0.0
        except ValueError:
            vat = 0.0
        try:
            disc = float(f_discount.value or 0)
        except ValueError:
            disc = 0.0
        return Invoice(
            customer_name=f_cust.value or "",
            vat_percent=vat,
            discount_percent=disc,
            lines=lines,
        )

    def refresh_form_totals():
        inv = _preview_invoice()
        form_sub_t.value = f"Subtotal:  {currency_symbol}{inv.subtotal:,.2f}"
        disc_pct = float(inv.discount_percent or 0)
        if disc_pct > 0:
            form_disc_t.value = (
                f"Discount ({disc_pct:.0f}%):  -{currency_symbol}{inv.discount_amount:,.2f}"
            )
            form_disc_t.visible = True
        else:
            form_disc_t.visible = False
        if inv.vat_percent and inv.vat_percent > 0:
            form_vat_t.value = (
                f"VAT ({inv.vat_percent:.0f}%):  {currency_symbol}{inv.vat_amount:,.2f}"
            )
            form_vat_t.visible = True
        else:
            form_vat_t.visible = False
        form_total_t.value = f"Total:  {currency_symbol}{inv.total:,.2f}"

    def refresh_draft_lines():
        form_lines_col.controls.clear()
        form_lines_col.controls.append(
            ft.Container(
                content=ft.Row([
                    ft.Text("#", color=P("muted"), size=11, width=24),
                    ft.Text("Item & Description", color=P("muted"), size=11, expand=4),
                    ft.Text("Qty", color=P("muted"), size=11, width=48),
                    ft.Text("Rate", color=P("muted"), size=11, width=80),
                    ft.Text("Amount", color=P("muted"), size=11, width=88),
                    ft.Text("", width=36),
                ], spacing=6),
                bgcolor=P("accent"),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            )
        )
        if not draft_lines:
            form_lines_col.controls.append(
                ft.Container(
                    content=ft.Text(
                        "No items yet — search catalog and click Add line.",
                        color=P("muted"),
                        size=12,
                    ),
                    padding=ft.Padding.symmetric(vertical=12, horizontal=8),
                )
            )
        for idx, row in enumerate(draft_lines, start=1):
            amount = round(float(row["quantity"]) * float(row["unit_price"]), 2)
            desc = (row.get("description") or "").strip()
            item_label = row["product_name"]
            if desc:
                item_label = f"{item_label} — {desc}"

            def rm_draft(i):
                def fn(_):
                    if 0 <= i < len(draft_lines):
                        draft_lines.pop(i)
                        refresh_draft_lines()
                        refresh_form_totals()
                        page.update()
                return fn

            form_lines_col.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Text(str(idx), color=P("muted"), size=12, width=24),
                        ft.Text(item_label, color=P("text"), size=12, expand=4),
                        ft.Text(str(row["quantity"]), color=P("text"), size=12, width=48),
                        ft.Text(
                            f"{currency_symbol}{float(row['unit_price']):,.2f}",
                            color=P("text"), size=12, width=80,
                        ),
                        ft.Text(
                            f"{currency_symbol}{amount:,.2f}",
                            color=P("green"), size=12, width=88,
                        ),
                        ft.IconButton(
                            ft.Icons.DELETE_OUTLINE,
                            icon_color=P("red"),
                            icon_size=16,
                            on_click=rm_draft(idx - 1),
                        ),
                    ], spacing=6),
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                )
            )
        refresh_form_totals()

    def add_draft_line(_):
        form_line_err.value = ""
        if not form_prod_dd.value:
            form_line_err.value = "Select an item from the catalog."
            page.update()
            return
        try:
            qty = float(form_f_qty.value or 1)
            if qty <= 0:
                raise ValueError
        except ValueError:
            form_line_err.value = "Enter a valid quantity."
            page.update()
            return
        try:
            prod = prod_svc.get_by_id(int(form_prod_dd.value))
        except ValueError as e:
            form_line_err.value = str(e)
            page.update()
            return
        price_val = form_f_price.value or ""
        try:
            unit_price = float(price_val) if price_val.strip() else prod.price
            if unit_price < 0:
                raise ValueError
        except ValueError:
            form_line_err.value = "Enter a valid rate."
            page.update()
            return
        draft_lines.append({
            "product_id": prod.id,
            "product_name": prod.name,
            "quantity": qty,
            "unit_price": unit_price,
            "description": (form_f_desc.value or "").strip(),
        })
        form_prod_dd.value = None
        form_f_qty.value = "1"
        form_f_price.value = ""
        form_f_desc.value = ""
        form_line_hint.value = ""
        refresh_draft_lines()
        page.update()

    def _toggle_vat_field(_=None):
        f_vat.disabled = not sw_include_vat.value
        if not sw_include_vat.value:
            f_vat.value = "0"
        elif not (f_vat.value or "").strip() or float(f_vat.value or 0) == 0:
            f_vat.value = str(int(default_vat) if default_vat == int(default_vat) else default_vat)
        refresh_form_totals()
        page.update()

    sw_include_vat.on_change = _toggle_vat_field
    f_vat.on_change = lambda _: refresh_form_totals()
    f_discount.on_change = lambda _: refresh_form_totals()

    def _toggle_draft_vat_field(_=None):
        f_draft_vat.disabled = not sw_draft_vat.value
        if not sw_draft_vat.value:
            f_draft_vat.value = "0"
        elif not (f_draft_vat.value or "").strip() or float(f_draft_vat.value or 0) == 0:
            f_draft_vat.value = str(int(default_vat) if default_vat == int(default_vat) else default_vat)
        page.update()

    sw_draft_vat.on_change = _toggle_draft_vat_field

    def _status_text():
        return detail_status_t if view_mode[0] == "detail" else form_status_t

    def _pdf_branding() -> dict:
        brand = dict(invoice_branding or {})
        if logo_svc:
            try:
                logo = logo_svc.get_logo()
                if logo:
                    local = resolve_stored_path(logo.stored_path)
                    if local and os.path.isfile(local):
                        brand["logo_url"] = resolve_ui_logo_url(local)
            except Exception:
                pass
        brand["logo_url"] = resolve_ui_logo_url(brand.get("logo_url"))
        profile = getattr(auth, "current_profile", None) if auth else None
        currency_code = ""
        if profile and getattr(profile, "currency", None):
            cur = str(profile.currency).strip()
            if cur and not cur.startswith("$"):
                currency_code = cur
        display_name = (
            brand.get("legal_name")
            or brand.get("brand_name")
            or business_name
        )
        return {
            "brand": brand,
            "currency_code": currency_code,
            "kwargs": {
                "business_name": display_name,
                "currency_symbol": currency_symbol,
                "accent_color": brand.get("accent_color"),
                "subtitle": brand.get("tagline") or "Workspace Operations",
                "footer_text": brand.get("footer_text") or brand.get("contact") or "",
                "branding": {
                    **brand,
                    "legal_name": brand.get("legal_name") or display_name,
                    "currency_code": currency_code,
                    "app_version": "0.1.0",
                },
            },
        }

    def _export_invoice_pdf(inv):
        pack = _pdf_branding()
        result = inv_svc.export_pdf_async(inv.id, **pack["kwargs"])
        if result.get("async"):
            # Worker not running (typical local dev) — generate synchronously.
            return inv_svc.export_pdf(inv.id, **pack["kwargs"])
        return result.get("invoice") or inv_svc.get_by_id(inv.id)

    def _pdf_status_text(inv) -> str:
        path = resolve_stored_path((getattr(inv, "pdf_path", "") or "").strip())
        if path and os.path.isfile(path):
            ts = getattr(inv, "pdf_generated_at", None)
            when = ts.strftime("%b %d, %Y %H:%M") if ts else "on file"
            return f"PDF stored in system ({when})"
        return ""

    def _business_details_hint() -> ft.Control | None:
        brand = dict(invoice_branding or {})
        missing = []
        if not (brand.get("invoice_address") or "").strip():
            missing.append("address")
        if not (brand.get("contact") or "").strip():
            missing.append("phone")
        if not (brand.get("tax_id") or "").strip():
            missing.append("TIN")
        if not missing:
            return None
        return panel(
            ft.Row([
                ft.Icon(ft.Icons.INFO_OUTLINE, color=P("amber"), size=18),
                ft.Text(
                    f"Add business {', '.join(missing)} in Admin Portal → Business Details "
                    f"so invoices print correctly.",
                    color=P("muted"),
                    size=12,
                    expand=True,
                ),
            ], spacing=10),
            padding=12,
            radius=10,
        )

    def _issuer_detail_lines() -> list:
        brand = dict(invoice_branding or {})
        lines: list[ft.Control] = []
        legal = (brand.get("legal_name") or business_name or "").strip()
        addr = (brand.get("invoice_address") or "").strip()
        phone = (brand.get("contact") or "").strip()
        tin = (brand.get("tax_id") or "").strip()
        email = (brand.get("support_email") or "").strip()
        if not any((legal, addr, phone, tin, email)):
            return lines
        if legal:
            lines.append(ft.Text(f"From: {legal}", color=P("muted"), size=11,
                                 weight=ft.FontWeight.W_600))
        for part in addr.replace("\r", "").split("\n"):
            part = part.strip()
            if part:
                lines.append(ft.Text(part, color=P("muted"), size=11))
        meta = []
        if phone:
            meta.append(f"Tel {phone}")
        if tin:
            meta.append(f"TIN {tin}")
        if email:
            meta.append(email)
        if meta:
            lines.append(ft.Text(" · ".join(meta), color=P("muted"), size=11))
        return lines

    def render_list():
        view_mode[0] = "list"
        refresh_list()
        list_controls = []
        hint = _business_details_hint()
        if hint:
            list_controls.append(hint)
        list_controls.extend([
            ft.Text("New Invoice", color=P("text"), size=13,
                    weight=ft.FontWeight.W_600),
            form_card,
            ft.Divider(color=P("accent")),
            ft.Text("All Invoices", color=P("text"), size=13,
                    weight=ft.FontWeight.W_600),
            list_col,
        ])
        invoice_body.controls = [
            ft.Container(
                content=ft.Column(
                    list_controls,
                    spacing=14,
                    tight=True,
                    expand=False,
                    horizontal_alignment=ft.CrossAxisAlignment.START,
                ),
                expand=False,
            ),
        ]

    def refresh_lines():
        lines_col.controls.clear()
        inv = current[0]
        if not inv or not inv.lines:
            lines_col.controls.append(
                ft.Text("No lines added.", color=P("muted"), size=13))
            return
        lines_col.controls.append(
            ft.Container(
                content=ft.Row([
                    ft.Text("Product",   color=P("muted"), size=12, expand=4),
                    ft.Text("Qty",       color=P("muted"), size=12, expand=1),
                    ft.Text("Price",     color=P("muted"), size=12, expand=2),
                    ft.Text("Subtotal",  color=P("muted"), size=12, expand=2),
                    ft.Text("",          color=P("muted"), size=12, expand=1),
                ], spacing=6),
                bgcolor=P("accent"), border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            )
        )
        for line in inv.lines:
            def rm(lid):
                def fn(_):
                    try:
                        current[0] = inv_svc.remove_line(
                            inv.id, lid)
                        refresh_lines()
                        refresh_totals()
                        page.update()
                    except ValueError as e:
                        line_err.value = str(e)
                        page.update()
                return fn

            can_del = inv.status == "Draft"
            lines_col.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Text(line.product_name, color=P("text"),
                                size=13, expand=4),
                        ft.Text(str(line.quantity), color=P("muted"),
                                size=13, expand=1),
                        ft.Text(f"{currency_symbol}{line.unit_price:.2f}",
                                color=P("muted"), size=13, expand=2),
                        ft.Text(f"{currency_symbol}{line.subtotal:.2f}",
                                color=P("green"), size=13, expand=2),
                        ft.IconButton(
                            ft.Icons.DELETE_OUTLINE,
                            icon_color=P("red"), icon_size=16,
                            on_click=rm(line.id),
                            disabled=not can_del,
                        ),
                    ], spacing=6),
                    bgcolor=P("surface"),
                    border=ft.Border.all(1, P("border")),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                )
            )

    def refresh_totals():
        inv = current[0]
        if not inv:
            return
        sub_t.value   = f"Subtotal:  {currency_symbol}{inv.subtotal:,.2f}"
        disc_pct = float(getattr(inv, "discount_percent", 0) or 0)
        if disc_pct > 0:
            disc_t.value = (
                f"Discount ({disc_pct:.0f}%):  -{currency_symbol}{inv.discount_amount:,.2f}"
            )
            disc_t.visible = True
        else:
            disc_t.visible = False
        if inv.vat_percent and inv.vat_percent > 0:
            vat_t.value = f"VAT ({inv.vat_percent:.0f}%):  {currency_symbol}{inv.vat_amount:,.2f}"
            vat_t.visible = True
        else:
            vat_t.visible = False
        total_t.value = f"TOTAL DUE:  {currency_symbol}{inv.total:,.2f}"

    def add_line(_):
        inv = current[0]
        if not inv:
            line_err.value = "Create an invoice first."
            page.update()
            return
        if not prod_dd.value:
            line_err.value = "Select a product."
            page.update()
            return
        try:
            qty = float(f_line_qty.value or 1)
        except ValueError:
            line_err.value = "Enter a valid quantity."
            page.update()
            return
        try:
            prod = prod_svc.get_by_id(int(prod_dd.value))
        except ValueError as e:
            line_err.value = str(e)
            page.update()
            return
        price_val = f_line_price.value or ""
        try:
            up = float(price_val) if price_val.strip() else prod.price
        except ValueError:
            line_err.value = "Enter a valid price."
            page.update()
            return
        try:
            current[0] = inv_svc.add_line(
                inv.id, prod.id, prod.name, qty, up,
                f_line_desc.value or "",
            )
            line_err.value    = ""
            prod_dd.value     = None
            f_line_qty.value  = ""
            f_line_price.value = ""
            f_line_desc.value  = ""
            refresh_lines()
            refresh_totals()
            page.update()
        except ValueError as e:
            line_err.value = str(e)
            page.update()

    def _detail_btn_row(items: list) -> ft.Row:
        """Never wrap=True inside ListView — web mis-measures → grey slab."""
        return ft.Row(
            items,
            spacing=8,
            wrap=False,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.START,
            alignment=ft.MainAxisAlignment.START,
        )

    def show_detail(inv):
        view_mode[0] = "detail"
        detail_status_t.value = ""
        try:
            inv = inv_svc.get_by_id(inv.id)
        except ValueError:
            pass
        current[0] = inv

        can_edit = inv.status == "Draft"

        issuer_lines = _issuer_detail_lines()

        btns = [
            ft.OutlinedButton(
                "← Back",
                on_click=lambda _: show_list(),
                style=ft.ButtonStyle(
                    side=ft.BorderSide(1, P("muted")), color=P("muted"),
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                ),
            ),
        ]
        if inv.status == "Draft":
            btns.append(ft.Button(
                "Confirm",
                icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                on_click=lambda _: do_confirm(inv.id),
                style=ft.ButtonStyle(
                    bgcolor=P("green"), color=P("on_accent"),
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                    elevation=0,
                ),
            ))
            btns.append(ft.OutlinedButton(
                "Delete",
                on_click=lambda _: do_delete(inv.id),
                style=ft.ButtonStyle(
                    side=ft.BorderSide(1, P("red")), color=P("red"),
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                ),
            ))
        if inv.status == "Confirmed":
            btns.append(ft.Button(
                "Mark Paid",
                icon=ft.Icons.PAYMENTS_OUTLINED,
                on_click=lambda _: do_paid(inv.id),
                style=ft.ButtonStyle(
                    bgcolor=P("amber"), color=P("on_accent"),
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                    elevation=0,
                ),
            ))
        if inv.status in ("Draft", "Confirmed"):
            btns.append(ft.OutlinedButton(
                "Cancel",
                on_click=lambda _: do_cancel(inv.id),
                style=ft.ButtonStyle(
                    side=ft.BorderSide(1, P("red")), color=P("red"),
                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                ),
            ))
        btns.append(btn_primary(
            "Generate PDF",
            icon=ft.Icons.PICTURE_AS_PDF_OUTLINED,
            on_click=lambda _: do_download_pdf(inv),
        ))
        btns.append(ft.Button(
            "Print",
            icon=ft.Icons.PRINT_OUTLINED,
            on_click=lambda _: do_print_pdf(inv),
            style=ft.ButtonStyle(
                bgcolor=P("accent"), color=P("text"),
                shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                elevation=0,
            ),
        ))

        detail_parts: list = [
            panel(
                ft.Column([
                    ft.Row([
                        ft.Column([
                            ft.Text(inv.invoice_number,
                                    color=P("red"), size=18,
                                    weight=ft.FontWeight.W_600),
                            ft.Text(inv.customer_name,
                                    color=P("text"), size=14,
                                    weight=ft.FontWeight.W_600),
                            ft.Text(inv.customer_email or "—",
                                    color=P("muted"), size=12),
                            ft.Text(inv.customer_address or "—",
                                    color=P("muted"), size=12),
                            ft.Text(
                                f"Due: {inv.due_date.isoformat() if getattr(inv, 'due_date', None) else '—'}",
                                color=P("muted"),
                                size=12,
                            ),
                        ], spacing=2, tight=True, expand=False),
                        ft.Column([
                            status_badge(inv.status),
                            ft.Text(
                                inv.created_at.strftime("%b %d, %Y"),
                                color=P("muted"), size=12),
                        ], horizontal_alignment=ft.CrossAxisAlignment.END,
                           spacing=2, tight=True, expand=False),
                    ], vertical_alignment=ft.CrossAxisAlignment.START),
                    *([ft.Divider(color=P("accent"), height=1)] + issuer_lines
                      if issuer_lines else []),
                    _detail_btn_row(btns),
                    detail_status_t,
                    pdf_stored_t,
                ], spacing=10, tight=True, expand=False),
                padding=14,
                expand=False,
            ),
        ]
        if can_edit:
            detail_parts.append(
                panel(
                    ft.Column([
                        ft.Text("Add Product Line", color=P("text"),
                                size=13, weight=ft.FontWeight.W_600),
                        ft.Row(
                            [prod_dd, f_line_qty, f_line_price],
                            spacing=10,
                            wrap=False,
                            scroll=ft.ScrollMode.AUTO,
                        ),
                        line_price_hint,
                        f_line_desc,
                        ft.Row([
                            ft.Button(
                                "Add Line",
                                icon=ft.Icons.ADD,
                                on_click=add_line,
                                style=ft.ButtonStyle(
                                    bgcolor=P("green"), color=P("on_accent"),
                                    shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                                    elevation=0,
                                ),
                            ),
                            line_err,
                        ], spacing=10),
                        ft.Divider(color=P("accent")),
                        ft.Text("Pricing options", color=P("text"), size=12,
                                weight=ft.FontWeight.W_600),
                        ft.Row(
                            [
                                sw_draft_vat,
                                f_draft_vat,
                                f_draft_discount,
                                btn_primary(
                                    "Apply",
                                    icon=ft.Icons.SAVE_OUTLINED,
                                    on_click=lambda _: apply_draft_pricing(),
                                ),
                            ],
                            spacing=10,
                            wrap=False,
                            scroll=ft.ScrollMode.AUTO,
                        ),
                    ], spacing=10, tight=True, expand=False),
                    padding=14,
                    expand=False,
                )
            )
        detail_parts.extend([
            ft.Text("Invoice Lines", color=P("text"), size=13,
                    weight=ft.FontWeight.W_600),
            ft.Container(content=lines_col, expand=False),
            panel(
                ft.Column([
                    sub_t, disc_t, vat_t,
                    ft.Divider(color=P("accent")),
                    total_t,
                ], spacing=6,
                   horizontal_alignment=ft.CrossAxisAlignment.END,
                   tight=True, expand=False),
                padding=14,
                expand=False,
            ),
        ])
        invoice_body.controls = [
            ft.Container(
                content=ft.Column(
                    detail_parts,
                    spacing=14,
                    tight=True,
                    expand=False,
                    horizontal_alignment=ft.CrossAxisAlignment.START,
                ),
                expand=False,
            ),
        ]
        refresh_lines()
        refresh_totals()
        stored_msg = _pdf_status_text(inv)
        if stored_msg:
            pdf_stored_t.value = stored_msg
            pdf_stored_t.visible = True
        else:
            pdf_stored_t.value = ""
            pdf_stored_t.visible = False
        sw_draft_vat.value = bool(inv.vat_percent and inv.vat_percent > 0)
        f_draft_vat.value = str(
            int(inv.vat_percent) if inv.vat_percent == int(inv.vat_percent) else inv.vat_percent
        ) if inv.vat_percent else "0"
        f_draft_vat.disabled = not sw_draft_vat.value
        f_draft_discount.value = str(
            int(inv.discount_percent)
            if getattr(inv, "discount_percent", 0) == int(getattr(inv, "discount_percent", 0) or 0)
            else getattr(inv, "discount_percent", 0)
        )

    def apply_draft_pricing():
        inv = current[0]
        if not inv or inv.status != "Draft":
            return
        try:
            vat = float(f_draft_vat.value or 0) if sw_draft_vat.value else 0.0
            disc = float(f_draft_discount.value or 0)
            if disc < 0 or disc > 100:
                raise ValueError("Discount must be between 0 and 100.")
            current[0] = inv_svc.update_draft_settings(
                inv.id, vat_percent=vat, discount_percent=disc,
            )
            refresh_totals()
            st = _status_text()
            st.value = "✓ Pricing updated."
            st.color = P("green")
            page.update()
        except ValueError as e:
            st = _status_text()
            st.value = str(e)
            st.color = P("red")
            page.update()

    def show_list():
        current[0]         = None
        draft_lines.clear()
        form_status_t.value     = ""
        detail_status_t.value   = ""
        render_list()
        refresh_draft_lines()
        page.update()

    def do_confirm(iid):
        try:
            current[0]     = inv_svc.confirm(iid)
            current[0]     = _export_invoice_pdf(current[0])
            detail_status_t.value = "✓ Confirmed and PDF saved."
            show_detail(current[0])
            refresh_list()
            page.update()
        except ValueError as e:
            detail_status_t.value = str(e)
            detail_status_t.color = P("red")
            page.update()

    def do_paid(iid):
        try:
            current[0]     = inv_svc.mark_paid(iid)
            current[0]     = _export_invoice_pdf(current[0])
            detail_status_t.value = "✓ Marked as Paid. PDF updated."
            show_detail(current[0])
            refresh_list()
            page.update()
        except ValueError as e:
            detail_status_t.value = str(e)
            detail_status_t.color = P("red")
            page.update()

    def do_cancel(iid):
        try:
            current[0]     = inv_svc.cancel(iid)
            detail_status_t.value = "Cancelled."
            show_detail(current[0])
            refresh_list()
            page.update()
        except ValueError as e:
            detail_status_t.value = str(e)
            detail_status_t.color = P("red")
            page.update()

    def do_delete(iid):
        try:
            inv_svc.delete(iid)
            show_list()
        except ValueError as e:
            detail_status_t.value = str(e)
            detail_status_t.color = P("red")
            page.update()

    async def _do_save_pdf():
        inv = pending_pdf["inv"]
        mode = pending_pdf["mode"]
        pending_pdf["inv"] = None
        pending_pdf["mode"] = "download"
        if not inv:
            return

        try:
            inv = _export_invoice_pdf(inv)
            abs_path = os.path.abspath(inv.pdf_path or "")
            if not abs_path or not os.path.isfile(abs_path):
                raise FileNotFoundError("PDF could not be stored.")

            if mode == "print":
                if pick_needs_file_bytes(page):
                    with open(abs_path, "rb") as fh:
                        pdf_bytes = fh.read()
                    await ft.FilePicker().save_file(
                        dialog_title="Save invoice PDF to print",
                        file_name=os.path.basename(abs_path),
                        src_bytes=pdf_bytes,
                    )
                    st = _status_text()
                    st.value = "✓ PDF downloaded — open it and use Print in your PDF viewer."
                    st.color = P("green")
                    page.update()
                    return
                await page.launch_url(Path(abs_path).as_uri())
                st = _status_text()
                st.value = "✓ PDF opened. Use the viewer's Print option."
                st.color = P("green")
                page.update()
                return

            ok_dl = await save_file_to_user(
                page,
                dialog_title="Download Invoice PDF",
                file_name=os.path.basename(abs_path),
                disk_source_path=abs_path,
            )
            if ok_dl:
                st = _status_text()
                st.value = "✓ Invoice PDF exported and saved in Documents."
                st.color = P("green")
                page.update()
        except Exception as e:
            st = _status_text()
            st.value = f"PDF error: {e}"
            st.color = P("red")
            page.update()

    def do_download_pdf(inv):
        pending_pdf["inv"] = inv
        pending_pdf["mode"] = "download"
        page.run_task(_do_save_pdf)

    def do_print_pdf(inv):
        pending_pdf["inv"] = inv
        pending_pdf["mode"] = "print"
        page.run_task(_do_save_pdf)

    def create_invoice(_):
        form_status_t.value = ""
        if not f_cust.value or not f_cust.value.strip():
            form_status_t.value = "Customer name is required."
            form_status_t.color = P("red")
            page.update()
            return
        if not draft_lines:
            form_status_t.value = "Add at least one line item from the catalog."
            form_status_t.color = P("red")
            page.update()
            return
        try:
            vat = float(f_vat.value or 0) if sw_include_vat.value else 0.0
            disc = float(f_discount.value or 0)
            if disc < 0 or disc > 100:
                raise ValueError("Discount must be between 0 and 100.")
        except ValueError as e:
            form_status_t.value = str(e) if "Discount" in str(e) else "Enter a valid VAT %."
            form_status_t.color = P("red")
            page.update()
            return
        due_date = None
        if (f_due.value or "").strip():
            try:
                due_date = date.fromisoformat((f_due.value or "").strip())
            except ValueError:
                form_status_t.value = "Use YYYY-MM-DD for due date."
                form_status_t.color = P("red")
                page.update()
                return
        try:
            current_user = auth.current_user if auth else None
            inv = inv_svc.create_invoice(
                customer_name=f_cust.value,
                customer_email=f_email.value or "",
                customer_address=f_addr.value or "",
                vat_percent=vat,
                discount_percent=disc,
                notes=f_notes.value or "",
                due_date=due_date,
                created_by=current_user.id if current_user else None,
            )
            for row in draft_lines:
                inv = inv_svc.add_line(
                    inv.id,
                    row["product_id"],
                    row["product_name"],
                    row["quantity"],
                    row["unit_price"],
                    row.get("description", ""),
                )
            current[0] = inv
            draft_lines.clear()
            for f in (f_cust, f_email, f_addr, f_notes, f_due):
                f.value = ""
            form_item_search.value = ""
            f_discount.value = "0"
            sw_include_vat.value = default_vat > 0
            f_vat.value = str(
                int(default_vat) if default_vat == int(default_vat) else default_vat
            )
            f_vat.disabled = not sw_include_vat.value
            refresh_product_options()
            refresh_draft_lines()
            refresh_list()
            current[0] = _export_invoice_pdf(inv)
            show_detail(current[0])
            page.update()
        except ValueError as e:
            form_status_t.value = str(e)
            form_status_t.color = P("red")
            page.update()

    def refresh_list(page_num=None):
        if page_num is not None:
            inv_list_page[0] = page_num
        list_col.controls.clear()
        pg = inv_svc.get_page(inv_list_page[0])
        all_inv = pg.items
        if not all_inv and pg.total == 0:
            list_col.controls.append(
                ft.Text("No invoices yet.", color=P("muted"), size=13))
            return
        list_col.controls.append(
            ft.Container(
                content=ft.Row([
                    ft.Text("Invoice #",  color=P("muted"), size=12, expand=3),
                    ft.Text("Customer",   color=P("muted"), size=12, expand=3),
                    ft.Text("Due",        color=P("muted"), size=12, expand=2),
                    ft.Text("Status",     color=P("muted"), size=12, expand=2),
                    ft.Text("Total",      color=P("muted"), size=12, expand=2),
                    ft.Text("",           color=P("muted"), size=12, expand=1),
                ], spacing=6),
                bgcolor=P("accent"), border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            )
        )
        for inv in all_inv:
            def open_fn(i):
                def fn(_):
                    try:
                        current[0] = inv_svc.get_by_id(i.id)
                    except ValueError:
                        current[0] = i
                    show_detail(current[0])
                    page.update()
                return fn

            row = panel(
                ft.Row([
                    ft.Text(inv.invoice_number, color=P("red"),
                            size=13, expand=3,
                            weight=ft.FontWeight.W_600),
                    ft.Text(inv.customer_name, color=P("text"),
                            size=13, expand=3),
                    ft.Text(
                        inv.due_date.isoformat() if getattr(inv, "due_date", None) else "—",
                        color=P("muted"),
                        size=13,
                        expand=2,
                    ),
                    ft.Container(content=status_badge(inv.status), expand=2),
                    ft.Text(f"{currency_symbol}{inv.total:,.2f}", color=P("green"),
                            size=13, expand=2),
                    ft.IconButton(
                        ft.Icons.PICTURE_AS_PDF_OUTLINED,
                        icon_color=P("primary"),
                        icon_size=17,
                        tooltip="Download PDF",
                        on_click=lambda e, i=inv: do_download_pdf(i),
                    ),
                    ft.IconButton(
                        ft.Icons.OPEN_IN_NEW_OUTLINED,
                        icon_color=P("green"), icon_size=17,
                        on_click=open_fn(inv),
                    ),
                ], spacing=6),
                padding=8,
                radius=8,
            )
            row.padding = ft.Padding.symmetric(horizontal=12, vertical=8)
            list_col.controls.append(row)
        if pg.total_pages > 1:
            list_col.controls.append(
                pagination_row(pg, on_page=lambda p: (refresh_list(p), page.update()))
            )

    form_card = panel(
        ft.Column([
            ft.Text("Bill To", color=P("text"), size=12, weight=ft.FontWeight.W_600),
            ft.Row([f_cust, f_email], spacing=10),
            ft.Row([f_addr, f_due], spacing=10),
            due_hint_t,
            ft.Divider(color=P("accent"), height=1),
            ft.Row([
                ft.Text("Line Items", color=P("text"), size=12, weight=ft.FontWeight.W_600),
                ft.Text(
                    "Search catalog, set qty/rate, then Add line",
                    color=P("muted"),
                    size=11,
                ),
            ], spacing=8, wrap=True),
            form_lines_col,
            ft.Container(
                content=ft.Column([
                    ft.Row([form_item_search, form_prod_dd], spacing=10),
                    form_line_hint,
                    ft.Row([form_f_qty, form_f_price, form_f_desc], spacing=10),
                    ft.Row([
                        ft.Button(
                            "Add line",
                            icon=ft.Icons.ADD,
                            on_click=add_draft_line,
                            style=ft.ButtonStyle(
                                bgcolor=P("green"), color=P("on_accent"),
                                shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                                elevation=0,
                            ),
                        ),
                        form_line_err,
                    ], spacing=10),
                ], spacing=8, tight=True),
                bgcolor=P("accent"),
                border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.all(12),
            ),
            panel(
                ft.Column([
                    form_sub_t, form_disc_t, form_vat_t,
                    ft.Divider(color=P("accent")),
                    form_total_t,
                ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.END, tight=True),
                padding=12,
                radius=10,
            ),
            ft.Divider(color=P("accent"), height=1),
            ft.Text("Tax & terms", color=P("text"), size=12, weight=ft.FontWeight.W_600),
            sw_include_vat,
            ft.Row([f_vat, f_discount], spacing=12),
            notes_wrap,
            ft.Row([
                ft.Button(
                    "Save Invoice",
                    icon=ft.Icons.SAVE_OUTLINED,
                    on_click=create_invoice,
                    style=ft.ButtonStyle(
                        bgcolor=P("red"), color=P("white"),
                        shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                        elevation=0,
                    ),
                ),
                form_status_t,
            ], spacing=10),
        ], spacing=10, tight=True),
        padding=14,
    )

    refresh_draft_lines()

    render_list()

    return ft.Container(
        expand=False,
        alignment=ft.Alignment.TOP_LEFT,
        content=ft.Column(
            [
                section_title("Invoices"),
                ft.Divider(color=P("accent")),
                invoice_body,
            ],
            spacing=14,
            tight=True,
            expand=False,
            horizontal_alignment=ft.CrossAxisAlignment.START,
        ),
    )
