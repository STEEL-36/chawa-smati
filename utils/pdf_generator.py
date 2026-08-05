"""Zoho Books–style invoice PDF generation (ReportLab)."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUTPUT_DIR = "invoices"
from utils.app_branding import APP_NAME, APP_VERSION, APP_BRAND_BLUE, APP_LOGO

from utils.storage import resolve_stored_path
INK = colors.HexColor("#1F2937")
MUTED = colors.HexColor("#6B7280")
TABLE_HEAD = colors.HexColor("#4B5563")
TABLE_BORDER = colors.HexColor("#D1D5DB")
BALANCE_BG = colors.HexColor("#E5E7EB")
ACCENT_DEFAULT = colors.HexColor(APP_BRAND_BLUE)
WHITE = colors.white


def _style(name: str, **kwargs) -> ParagraphStyle:
    return ParagraphStyle(name=name, **kwargs)


def _hex_color(value: str | None, fallback=ACCENT_DEFAULT):
    if not value:
        return fallback
    try:
        v = str(value).strip()
        if not v.startswith("#"):
            v = f"#{v}"
        return colors.HexColor(v)
    except Exception:
        return fallback


def _resolve_logo(logo_path: str, max_w: float = 48 * mm, max_h: float = 16 * mm):
    raw = (logo_path or "").strip()
    if not raw:
        return None
    if raw.lower().startswith(("http://", "https://")):
        return None
    if raw.startswith("data:"):
        try:
            import base64
            import tempfile

            header, _, b64 = raw.partition(",")
            if not b64:
                return None
            ext = ".png"
            if "jpeg" in header or "jpg" in header:
                ext = ".jpg"
            data = base64.b64decode(b64)
            fd, path = tempfile.mkstemp(suffix=ext, prefix="biztrack_logo_")
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            return RLImage(path, width=max_w, height=max_h, kind="proportional")
        except Exception:
            return None
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [raw]
    if raw.startswith("/"):
        candidates.append(raw.lstrip("/"))
        candidates.append(os.path.join(root, raw.lstrip("/").replace("/", os.sep)))
    if not os.path.isabs(raw):
        candidates.append(os.path.abspath(raw))
        candidates.append(os.path.join(root, raw.replace("/", os.sep)))
    for path in candidates:
        resolved = resolve_stored_path(path)
        if resolved and os.path.isfile(resolved):
            path = resolved
        if not os.path.isfile(path):
            continue
        if os.path.splitext(path)[1].lower() == ".svg":
            continue
        try:
            return RLImage(path, width=max_w, height=max_h, kind="proportional")
        except Exception:
            continue
    return None


def _make_qr_image(data: str, size_mm: float = 30 * mm):
    """Build a ReportLab Image for a QR code (local qrcode lib, else qrserver)."""
    import tempfile
    from urllib.parse import quote_plus

    raw = (data or "").strip()
    if not raw:
        return None

    path = None
    try:
        import qrcode

        # Use a higher internal pixel density + stronger error correction.
        # This makes long invoice-verify URLs more reliably scannable from printed PDFs.
        qr = qrcode.QRCode(
            version=None,
            box_size=10,
            border=4,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
        )
        qr.add_data(raw)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        fd, path = tempfile.mkstemp(suffix=".png", prefix="invoice_qr_")
        os.close(fd)
        img.save(path)
    except Exception:
        path = None
        try:
            import urllib.request

            url = "https://api.qrserver.com/v1/create-qr-code/?size=220x220&data=" + quote_plus(raw)
            fd, path = tempfile.mkstemp(suffix=".png", prefix="invoice_qr_")
            os.close(fd)
            urllib.request.urlretrieve(url, path)
        except Exception:
            return None
    try:
        return RLImage(path, width=size_mm, height=size_mm)
    except Exception:
        return None


def _system_logo(max_w: float = 16 * mm, max_h: float = 5.5 * mm):
    """Small product mark for invoice PDF footer."""
    img = _resolve_logo(APP_LOGO, max_w=max_w, max_h=max_h)
    if img:
        return img
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for rel in ("assets/tibaerp_logo.png", "assets/chawa_smati_logo.png"):
        path = os.path.join(root, rel.replace("/", os.sep))
        if os.path.isfile(path):
            try:
                return RLImage(path, width=max_w, height=max_h, kind="proportional")
            except Exception:
                continue
    return None


def _money(amount: float, currency_symbol: str, currency_code: str = "") -> str:
    sym = (currency_symbol or "").strip()
    code = (currency_code or "").strip()
    formatted = f"{amount:,.2f}"
    if sym and sym.isalpha() and len(sym) <= 4:
        return f"{sym}{formatted}"
    if sym:
        return f"{sym}{formatted}"
    if code:
        return f"{code}{formatted}"
    return formatted


def _balance_due(invoice) -> float:
    status = str(getattr(invoice, "status", "") or "").strip().lower()
    if status == "paid":
        return 0.0
    return float(getattr(invoice, "total", 0) or 0)


def _payment_terms(invoice) -> str:
    due = getattr(invoice, "due_date", None)
    created = getattr(invoice, "created_at", None)
    if due and created:
        try:
            if due <= created.date():
                return "Due on Receipt"
        except Exception:
            pass
    if due:
        return "Due on Due Date"
    return "Due on Receipt"


def generate_pdf(
    invoice,
    business_name: str = APP_NAME,
    currency_symbol: str = "$",
    accent_color: str | None = None,
    subtitle: str = "",
    footer_text: str = "",
    *,
    branding: dict[str, Any] | None = None,
    output_dir: str | None = None,
    verify_url: str | None = None,
) -> str:
    """
    Generate a Zoho Books–style invoice PDF.

    Branding keys (optional): legal_name, logo_url, invoice_address, contact,
    support_email, tax_id, footer_text, tagline, currency_code, payment_notes.
    """
    b = branding or {}
    legal_name = (b.get("legal_name") or business_name or APP_NAME).strip()
    display_name = legal_name or business_name
    logo_path = (b.get("logo_url") or "").strip()
    org_address = (b.get("invoice_address") or "").strip()
    org_phone = (b.get("contact") or "").strip()
    org_email = (b.get("support_email") or "").strip()
    org_tax_id = (b.get("tax_id") or b.get("tin") or "").strip()
    payment_notes = (b.get("payment_notes") or b.get("footer_text") or footer_text or "").strip()
    currency_code = (b.get("currency_code") or "").strip()
    app_version = (b.get("app_version") or APP_VERSION).strip()
    accent = _hex_color(accent_color or b.get("accent_color"))

    os.makedirs(output_dir or OUTPUT_DIR, exist_ok=True)
    dest_dir = output_dir or OUTPUT_DIR
    safe_num = str(invoice.invoice_number or "invoice").replace("/", "-").replace("\\", "-")
    filepath = os.path.join(dest_dir, f"{safe_num}.pdf")

    page_w, _ = A4
    margin = 15 * mm
    W = page_w - 2 * margin

    doc = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Invoice {invoice.invoice_number}",
        author=display_name,
    )

    story: list = []
    balance = _balance_due(invoice)
    inv_date = invoice.created_at.strftime("%d %b %Y") if getattr(invoice, "created_at", None) else "—"
    due_date = invoice.due_date.strftime("%d %b %Y") if getattr(invoice, "due_date", None) else inv_date
    terms = _payment_terms(invoice)

    # ── Header: logo + company (left) | INVOICE meta (right) ─────────────
    logo = _resolve_logo(logo_path, max_w=52 * mm, max_h=20 * mm)
    left_bits: list = []
    if logo:
        left_bits.append(logo)
        left_bits.append(Spacer(1, 2 * mm))
    left_bits.append(
        Paragraph(display_name, _style("co", fontSize=11, textColor=INK, fontName="Helvetica-Bold"))
    )
    if subtitle:
        left_bits.append(
            Paragraph(subtitle, _style("sub", fontSize=8, textColor=MUTED, fontName="Helvetica"))
        )
    for line in org_address.replace("\r", "").split("\n"):
        line = line.strip()
        if line:
            left_bits.append(
                Paragraph(line, _style(f"addr_{line[:8]}", fontSize=9, textColor=INK, fontName="Helvetica"))
            )
    if org_phone:
        left_bits.append(
            Paragraph(f"Phone: {org_phone}", _style("ph", fontSize=9, textColor=INK, fontName="Helvetica"))
        )
    if org_tax_id:
        left_bits.append(
            Paragraph(f"TIN: {org_tax_id}", _style("tin", fontSize=9, textColor=INK, fontName="Helvetica"))
        )
    if org_email:
        left_bits.append(
            Paragraph(org_email, _style("em", fontSize=9, textColor=MUTED, fontName="Helvetica"))
        )

    right_meta = Table(
        [
            [Paragraph("INVOICE", _style("inv_t", fontSize=20, textColor=INK, fontName="Helvetica-Bold", alignment=TA_RIGHT))],
            [Paragraph(f"# {invoice.invoice_number}", _style("inv_n", fontSize=10, textColor=MUTED, fontName="Helvetica", alignment=TA_RIGHT))],
            [Spacer(1, 2 * mm)],
            [
                Paragraph(
                    f"Balance Due<br/><b>{_money(balance, currency_symbol, currency_code)}</b>",
                    _style("bal", fontSize=9, textColor=INK, fontName="Helvetica", alignment=TA_RIGHT, leading=14),
                )
            ],
        ],
        colWidths=[W * 0.38],
    )
    right_meta.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "RIGHT"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))

    header = Table(
        [[left_bits, right_meta]],
        colWidths=[W * 0.58, W * 0.42],
    )
    header.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(header)
    story.append(Spacer(1, 8 * mm))

    # ── Bill To (left) | Invoice dates (right) ───────────────────────────
    bill_block = [
        Paragraph("Bill To", _style("bt_l", fontSize=8, textColor=MUTED, fontName="Helvetica-Bold")),
        Spacer(1, 1 * mm),
        Paragraph(invoice.customer_name, _style("bt_n", fontSize=10, textColor=INK, fontName="Helvetica-Bold")),
    ]
    if invoice.customer_email:
        bill_block.append(Paragraph(invoice.customer_email, _style("bt_e", fontSize=9, textColor=INK, fontName="Helvetica")))
    if invoice.customer_address:
        for line in str(invoice.customer_address).replace("\r", "").split("\n"):
            line = line.strip()
            if line:
                bill_block.append(Paragraph(line, _style("bt_a", fontSize=9, textColor=INK, fontName="Helvetica")))

    meta_rows = [
        ("Invoice Date :", inv_date),
        ("Terms :", terms),
        ("Due Date :", due_date),
    ]
    meta_table = Table(
        [
            [
                Paragraph(k, _style(f"mk{i}", fontSize=9, textColor=MUTED, fontName="Helvetica", alignment=TA_RIGHT)),
                Paragraph(v, _style(f"mv{i}", fontSize=9, textColor=INK, fontName="Helvetica-Bold", alignment=TA_RIGHT)),
            ]
            for i, (k, v) in enumerate(meta_rows)
        ],
        colWidths=[W * 0.16, W * 0.18],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )

    info = Table([[bill_block, meta_table]], colWidths=[W * 0.55, W * 0.45])
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(info)
    story.append(Spacer(1, 6 * mm))

    # ── Line items (Zoho-style table) ────────────────────────────────────
    cw = [W * 0.06, W * 0.40, W * 0.12, W * 0.20, W * 0.22]
    header_style = _style("th", fontSize=8, textColor=WHITE, fontName="Helvetica-Bold")
    hdr_r = _style("thr", fontSize=8, textColor=WHITE, fontName="Helvetica-Bold", alignment=TA_RIGHT)
    rows = [
        [
            Paragraph("#", header_style),
            Paragraph("Item &amp; Description", header_style),
            Paragraph("Qty", hdr_r),
            Paragraph("Rate", hdr_r),
            Paragraph("Amount", hdr_r),
        ]
    ]
    for idx, line in enumerate(invoice.lines or [], start=1):
        desc = (getattr(line, "description", "") or "").strip()
        item_html = line.product_name
        if desc:
            item_html += f"<br/><font size='8' color='#6B7280'>{desc}</font>"
        rows.append(
            [
                Paragraph(str(idx), _style(f"i{idx}", fontSize=9, textColor=INK, fontName="Helvetica")),
                Paragraph(item_html, _style(f"d{idx}", fontSize=9, textColor=INK, fontName="Helvetica")),
                Paragraph(f"{line.quantity:,.2f}", _style(f"q{idx}", fontSize=9, textColor=INK, fontName="Helvetica", alignment=TA_RIGHT)),
                Paragraph(_money(line.unit_price, currency_symbol, currency_code), _style(f"r{idx}", fontSize=9, textColor=INK, fontName="Helvetica", alignment=TA_RIGHT)),
                Paragraph(_money(line.subtotal, currency_symbol, currency_code), _style(f"a{idx}", fontSize=9, textColor=INK, fontName="Helvetica-Bold", alignment=TA_RIGHT)),
            ]
        )

    if len(rows) == 1:
        rows.append(
            [
                Paragraph("1", _style("e1", fontSize=9, textColor=MUTED, fontName="Helvetica")),
                Paragraph("—", _style("e2", fontSize=9, textColor=MUTED, fontName="Helvetica")),
                Paragraph("—", _style("e3", fontSize=9, textColor=MUTED, fontName="Helvetica", alignment=TA_RIGHT)),
                Paragraph("—", _style("e4", fontSize=9, textColor=MUTED, fontName="Helvetica", alignment=TA_RIGHT)),
                Paragraph(_money(0, currency_symbol, currency_code), _style("e5", fontSize=9, textColor=MUTED, fontName="Helvetica", alignment=TA_RIGHT)),
            ]
        )

    line_table = Table(rows, colWidths=cw, repeatRows=1)
    line_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), TABLE_HEAD),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, TABLE_HEAD),
                ("LINEBELOW", (0, 1), (-1, -1), 0.25, TABLE_BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(line_table)
    story.append(Spacer(1, 4 * mm))

    # ── Totals (right-aligned, Zoho-style) ───────────────────────────────
    totals_w = W * 0.38
    totals_label = W * 0.22
    totals_val = W * 0.16

    def _tot_row(label: str, value: str, bold: bool = False):
        fn = "Helvetica-Bold" if bold else "Helvetica"
        return [
            Paragraph("", _style("sp", fontSize=1)),
            Paragraph(label, _style(f"tl_{label}", fontSize=9, textColor=MUTED, fontName=fn, alignment=TA_RIGHT)),
            Paragraph(value, _style(f"tv_{label}", fontSize=9, textColor=INK, fontName=fn, alignment=TA_RIGHT)),
        ]

    totals = Table(
        [
            _tot_row("Sub Total", _money(invoice.subtotal, currency_symbol, currency_code)),
        ]
        + (
            [_tot_row(
                f"Discount ({invoice.discount_percent:.0f}%)",
                f"-{_money(invoice.discount_amount, currency_symbol, currency_code)}",
            )]
            if float(getattr(invoice, "discount_percent", 0) or 0) > 0
            else []
        )
        + (
            [_tot_row(f"Tax ({invoice.vat_percent:.0f}%)", _money(invoice.vat_amount, currency_symbol, currency_code))]
            if float(getattr(invoice, "vat_percent", 0) or 0) > 0
            else []
        )
        + [_tot_row("Total", _money(invoice.total, currency_symbol, currency_code), bold=True)],
        colWidths=[W - totals_w, totals_label, totals_val],
    )
    totals.setStyle(
        TableStyle(
            [
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(totals)
    story.append(Spacer(1, 2 * mm))

    balance_row = Table(
        [
            [
                Paragraph("", _style("bs", fontSize=1)),
                Paragraph("Balance Due", _style("bl", fontSize=10, textColor=INK, fontName="Helvetica-Bold", alignment=TA_RIGHT)),
                Paragraph(
                    _money(balance, currency_symbol, currency_code),
                    _style("bv", fontSize=10, textColor=accent, fontName="Helvetica-Bold", alignment=TA_RIGHT),
                ),
            ]
        ],
        colWidths=[W - totals_w, totals_label, totals_val],
    )
    balance_row.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (1, 0), (-1, 0), BALANCE_BG),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (1, 0), (-1, 0), 8),
                ("RIGHTPADDING", (1, 0), (-1, 0), 8),
            ]
        )
    )
    story.append(balance_row)

    # ── Notes / payment details ──────────────────────────────────────────
    notes_text = (invoice.notes or "").strip()
    combined_notes = notes_text
    if payment_notes and payment_notes not in notes_text:
        combined_notes = (notes_text + "\n\n" + payment_notes).strip() if notes_text else payment_notes

    if combined_notes:
        story.append(Spacer(1, 8 * mm))
        story.append(Paragraph("Notes", _style("nl", fontSize=9, textColor=INK, fontName="Helvetica-Bold")))
        story.append(Spacer(1, 2 * mm))
        for line in combined_notes.replace("\r", "").split("\n"):
            line = line.strip()
            if line:
                story.append(
                    Paragraph(line, _style("nb", fontSize=9, textColor=MUTED, fontName="Helvetica", alignment=TA_LEFT))
                )

    # ── Verification QR (unique per invoice, signed by the system) ───────
    qr_img = _make_qr_image(verify_url or "")
    if qr_img:
        story.append(Spacer(1, 8 * mm))
        verify_label = Paragraph(
            "Scan to verify<br/>Authentic invoice<br/>issued by this business<br/>via TibaERP",
            _style("qr_lbl", fontSize=8, textColor=MUTED, fontName="Helvetica", leading=11),
        )
        qr_table = Table(
            [[qr_img, verify_label]],
            colWidths=[32 * mm, W - 32 * mm],
        )
        qr_table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        story.append(qr_table)

    # ── Footer: small system logo + version ───────────────────────────────
    story.append(Spacer(1, 12 * mm))
    story.append(HRFlowable(width=W, thickness=0.5, color=TABLE_BORDER, spaceAfter=4))
    sys_logo = _system_logo(max_w=16 * mm, max_h=5.5 * mm)
    ver_para = Paragraph(
        f"v{app_version}",
        _style("ft", fontSize=7, textColor=MUTED, fontName="Helvetica", alignment=TA_LEFT),
    )
    if sys_logo:
        footer = Table(
            [[sys_logo, ver_para]],
            colWidths=[18 * mm, W - 18 * mm],
        )
        footer.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        story.append(footer)
    else:
        story.append(
            Paragraph(
                f"{APP_NAME} — v{app_version}",
                _style("ft", fontSize=7, textColor=MUTED, fontName="Helvetica", alignment=TA_LEFT),
            )
        )

    doc.build(story)
    return filepath
