"""Generate KiliMax-style landing product previews (framed app screenshots)."""

from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "landing")

# Card export — wide frame with padding (matches KiliMax-style feature cards)
FRAME_W, FRAME_H = 880, 520
PAD = 36
WIN_W, WIN_H = FRAME_W - PAD * 2, FRAME_H - PAD * 2

FRAME_BG = "#EEF2F6"
BG = "#F8FAFC"
SURFACE = "#FFFFFF"
BORDER = "#E2E8F0"
ACCENT = "#F1F5F9"
NAV = "#FFFFFF"
NAV_ACTIVE = "#EEF2FF"
TEXT = "#0F172A"
MUTED = "#64748B"
PRIMARY = "#2C3E9A"
GREEN = "#059669"
RED = "#DC2626"
AMBER = "#D97706"
BLUE = "#2563EB"
WHITE = "#FFFFFF"


def _font(size: int, bold: bool = False):
    names = ["segoeui.ttf", "Segoe UI.ttf", "arial.ttf"]
    bold_names = ["segoeuib.ttf", "Segoe UI Bold.ttf", "arialbd.ttf"]
    for name in (bold_names if bold else names):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _rr(d: ImageDraw.ImageDraw, xy, r: int, fill: str, outline: str | None = None):
    d.rounded_rectangle(list(xy), radius=r, fill=fill, outline=outline)


def _frame(inner: Image.Image) -> Image.Image:
    """Light-grey outer frame like KiliMax feature cards."""
    out = Image.new("RGB", (FRAME_W, FRAME_H), FRAME_BG)
    x = (FRAME_W - inner.width) // 2
    y = (FRAME_H - inner.height) // 2
    out.paste(inner, (x, y))
    return out


def _window(title: str, sidebar: list[tuple[str, bool]], draw_body) -> Image.Image:
    img = Image.new("RGB", (WIN_W, WIN_H), BG)
    d = ImageDraw.Draw(img)
    _rr(d, (0, 0, WIN_W, WIN_H), 16, SURFACE, BORDER)
    # Sidebar
    sw = 148
    _rr(d, (8, 8, sw + 8, WIN_H - 8), 12, NAV, BORDER)
    d.text((22, 22), "Chawa", fill=PRIMARY, font=_font(13, True))
    d.text((22, 40), "Smart ERP", fill=MUTED, font=_font(9))
    y = 68
    for label, active in sidebar:
        if active:
            _rr(d, (16, y - 2, sw, y + 24), 8, NAV_ACTIVE)
            d.text((26, y + 2), label, fill=PRIMARY, font=_font(10, True))
        else:
            d.text((26, y + 2), label, fill=MUTED, font=_font(10))
        y += 30
    # Main pane
    mx, my = sw + 20, 16
    mw, mh = WIN_W - mx - 12, WIN_H - 24
    _rr(d, (mx, my, mx + mw, my + mh), 12, SURFACE, BORDER)
    d.text((mx + 16, my + 14), title, fill=TEXT, font=_font(16, True))
    draw_body(d, mx + 12, my + 44, mw - 24, mh - 56)
    return img


def _line_chart(d, x, y, w, h, title: str, points: list[int]):
    _rr(d, (x, y, x + w, y + h), 10, ACCENT, BORDER)
    d.text((x + 12, y + 10), title, fill=TEXT, font=_font(11, True))
    base = y + h - 24
    px, py = None, None
    step = (w - 48) // max(len(points) - 1, 1)
    sx = x + 20
    for i, val in enumerate(points):
        cx = sx + i * step
        cy = base - int((h - 50) * val / 100)
        if px is not None:
            d.line([(px, py), (cx, cy)], fill=PRIMARY, width=2)
        px, py = cx, cy
        d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=PRIMARY)


def _bar_chart(d, x, y, w, h, title: str, vals: list[tuple[str, int, str]]):
    _rr(d, (x, y, x + w, y + h), 10, ACCENT, BORDER)
    d.text((x + 12, y + 10), title, fill=TEXT, font=_font(11, True))
    bx = x + 20
    max_v = max(v for _, v, _ in vals) or 1
    for label, val, color in vals:
        bh = int((h - 56) * val / max_v)
        d.rounded_rectangle([bx, y + h - 22 - bh, bx + 36, y + h - 22], radius=4, fill=color)
        d.text((bx + 4, y + h - 16), label[:3], fill=MUTED, font=_font(8))
        bx += 44


def _mini_kpis(d, x, y, w, items: list[tuple[str, str]]):
    gap = 10
    cw = (w - gap * (len(items) - 1)) // len(items)
    for i, (val, lbl) in enumerate(items):
        cx = x + i * (cw + gap)
        _rr(d, (cx, y, cx + cw, y + 52), 8, ACCENT, BORDER)
        d.text((cx + 10, y + 10), val, fill=TEXT, font=_font(14, True))
        d.text((cx + 10, y + 30), lbl, fill=MUTED, font=_font(9))


def _data_table(d, x, y, w, h, headers, rows, widths):
    _rr(d, (x, y, x + w, y + h), 8, SURFACE, BORDER)
    hx = x + 10
    for hdr, cw in zip(headers, widths):
        d.text((hx, y + 8), hdr, fill=MUTED, font=_font(9, True))
        hx += cw
    d.line([(x + 6, y + 28), (x + w - 6, y + 28)], fill=BORDER)
    ry = y + 34
    for row in rows:
        cx = x + 10
        for cell, cw in zip(row, widths):
            col = GREEN if cell in ("Paid", "Active", "Confirmed") else TEXT
            if cell == "Low":
                col = AMBER
            d.text((cx, ry), str(cell)[:22], fill=col, font=_font(9))
            cx += cw
        ry += 22


def draw_reports(d, x, y, w, h):
    hw = (w - 12) // 2
    _line_chart(d, x, y, hw, h - 8, "Store Overview — Sales", [32, 45, 40, 58, 52, 68, 74, 82])
    _bar_chart(d, x + hw + 12, y, hw, h - 8, "Stock Summary", [
        ("Mon", 55, PRIMARY), ("Tue", 72, BLUE), ("Wed", 48, GREEN),
        ("Thu", 80, PRIMARY), ("Fri", 65, AMBER),
    ])


def draw_inventory(d, x, y, w, h):
    _mini_kpis(d, x, y, w, [("568", "Total Products"), ("534", "Active"), ("18", "Low Stock")])
    _data_table(
        d, x, y + 62, w, h - 62,
        ["SKU", "Product", "Qty", "Status"],
        [
            ["GB-104", "Gear Box Assy", "142", "Active"],
            ["BP-220", "Brake Pads", "18", "Low"],
            ["HB-088", "Handle Bars", "256", "Active"],
            ["MO-5W30", "Motor Oil 5W", "89", "Active"],
        ],
        [70, 180, 50, 70],
    )


def draw_invoices(d, x, y, w, h):
    _mini_kpis(d, x, y, w, [("TZS 12.4M", "Outstanding"), ("42", "Open Invoices"), ("96%", "Collected")])
    _data_table(
        d, x, y + 62, w, h - 62,
        ["Customer", "Date", "Invoice #", "Total"],
        [
            ["Imaka Traders", "08 Jul 26", "INV/2026/0042", "TSh 2.4M"],
            ["Nyanza Motors", "07 Jul 26", "INV/2026/0041", "TSh 890K"],
            ["Coastal Ltd", "06 Jul 26", "INV/2026/0040", "TSh 1.1M"],
        ],
        [140, 80, 110, 100],
    )


def draw_pos(d, x, y, w, h):
    lw = int(w * 0.55)
    _data_table(d, x, y, lw, h, ["Item", "Qty", "Total"], [
        ["Brake Disc", "2", "TSh 84,000"],
        ["Oil Filter", "1", "TSh 12,500"],
        ["Wiper Blade", "3", "TSh 18,000"],
    ], [120, 40, 90])
    rx = x + lw + 12
    rw = w - lw - 12
    _rr(d, (rx, y, rx + rw, y + h), 10, PRIMARY)
    d.text((rx + 16, y + 16), "Checkout", fill=WHITE, font=_font(13, True))
    d.text((rx + 16, y + 42), "TSh 114,500", fill="#E0E7FF", font=_font(16, True))
    _rr(d, (rx + 16, y + 80, rx + rw - 16, y + 118), 8, WHITE)
    d.text((rx + 32, y + 96), "Complete Sale", fill=PRIMARY, font=_font(11, True))


def draw_accounting(d, x, y, w, h):
    _mini_kpis(d, x, y, w, [("TZS 237M", "Revenue"), ("TZS 7.2M", "Expenses"), ("37%", "Margin")])
    _data_table(
        d, x, y + 62, w, h - 62,
        ["Code", "Account", "Type", "Balance"],
        [
            ["1000", "Cash & Bank", "Asset", "TSh 42.1M"],
            ["2000", "Payables", "Liability", "TSh 8.4M"],
            ["4000", "Sales Revenue", "Income", "TSh 237M"],
            ["5000", "COGS", "Expense", "TSh 149M"],
        ],
        [50, 170, 80, 110],
    )


def draw_hr(d, x, y, w, h):
    _mini_kpis(d, x, y, w, [("48", "Employees"), ("3", "Leave Pending"), ("12", "Open Roles")])
    _data_table(
        d, x, y + 62, w, h - 62,
        ["Name", "Department", "Role", "Status"],
        [
            ["Amina Hassan", "Finance", "Accountant", "Active"],
            ["John Mwangi", "Warehouse", "Supervisor", "Active"],
            ["Sarah Kimaro", "Sales", "Rep", "Active"],
        ],
        [150, 110, 100, 70],
    )


def draw_hero_ops(d, x, y, w, h):
    _mini_kpis(d, x, y, w, [("TZS 237M", "Revenue"), ("37%", "Margin"), ("12", "Branches")])
    _data_table(d, x, y + 62, w, h - 62, ["Module", "Today", "Status"], [
        ["Sales", "TZS 12.4M", "Live"],
        ["Inventory", "1,248 SKUs", "Synced"],
        ["Finance", "3 bills due", "On track"],
    ], [160, 140, 100])


SCENES = {
    "feature_reports.png": ("Store Overview", [("Home", True), ("Sales", False), ("Inventory", False), ("Finance", False)], draw_reports),
    "feature_inventory.png": ("Product Management", [("Home", False), ("Inventory", True), ("Sales", False), ("Purchases", False)], draw_inventory),
    "feature_invoices.png": ("Invoices", [("Home", False), ("Sales", True), ("Invoices", True), ("CRM", False)], draw_invoices),
    "feature_pos.png": ("Point of Sale", [("Home", False), ("Sales", True), ("Restaurant", False), ("Inventory", False)], draw_pos),
    "feature_accounting.png": ("Chart of Accounts", [("Home", False), ("Accounts", True), ("Expenses", False), ("Reports", False)], draw_accounting),
    "feature_hr.png": ("Employees", [("Home", False), ("HR", True), ("Staff", False), ("Documents", False)], draw_hr),
    "hero_pos.png": ("Point of Sale", [("Home", False), ("Sales", True), ("POS", True), ("Inventory", False)], draw_pos),
    "hero_erp.png": ("Executive Dashboard", [("Home", True), ("Manager Ops", False), ("Inventory", False), ("Accounts", False)], draw_hero_ops),
    "hero_ecom.png": ("Analytics", [("Home", False), ("Reports", True), ("CRM", False), ("Accounts", False)], draw_reports),
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for filename, (title, nav, drawer) in SCENES.items():
        inner = _window(title, nav, drawer)
        img = _frame(inner)
        path = os.path.join(OUT, filename)
        img.save(path, "PNG", optimize=True)
        print("wrote", path)


if __name__ == "__main__":
    main()
