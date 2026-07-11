"""Report export helpers — CSV, Excel, PDF from canonical report rows."""

from __future__ import annotations

import io
import json
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from services.reporting import CANONICAL_REPORT_HEADERS


def rows_from_records(records: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in records:
        payload = json.loads(getattr(r, "payload_json", None) or "{}")
        if payload:
            out.append(payload)
    return out


def export_csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    import csv

    buf = io.StringIO()
    headers = ["report_family", "record_type", "reference", "item_name", "amount", "currency", "status"]
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([row.get(h, "") for h in headers])
    return buf.getvalue().encode("utf-8-sig")


def export_excel_bytes(rows: list[dict[str, Any]], *, title: str = "Report") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31] or "Report"
    headers = [h for h in CANONICAL_REPORT_HEADERS if h in {
        "report_family", "report_type", "reference", "item_name", "amount", "currency",
        "status", "category", "customer_name", "employee_name", "event_date",
    }]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([row.get(h, "") for h in headers])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_pdf_bytes(rows: list[dict[str, Any]], *, title: str = "Business Report") -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), title=title)
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles["Title"]), Spacer(1, 12)]

    headers = ["Family", "Type", "Reference", "Item", "Amount", "Currency", "Status"]
    keys = ["report_family", "report_type", "reference", "item_name", "amount", "currency", "status"]
    table_data = [headers]
    for row in rows[:500]:
        table_data.append([str(row.get(k, "")) for k in keys])

    table = Table(table_data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6C63FF")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
    ]))
    story.append(table)
    doc.build(story)
    return buf.getvalue()


def export_docx_bytes(rows: list[list[str]], *, title: str = "Department Report") -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(title, 0)
    if not rows:
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    for ri, row in enumerate(rows):
        for ci, cell in enumerate(row):
            table.rows[ri].cells[ci].text = str(cell)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_pptx_bytes(rows: list[list[str]], *, title: str = "Department Report") -> bytes:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    # Blank layout — Flet-compatible (no placeholder dependency)
    blank = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[5]
    slide = prs.slides.add_slide(blank)
    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.6))
    box.text_frame.text = title
    body = slide.shapes.add_textbox(Inches(0.5), Inches(1.0), Inches(9), Inches(5.5))
    tf = body.text_frame
    tf.word_wrap = True
    tf.text = f"Records: {max(0, len(rows) - 1)}"
    for row in rows[1:16]:
        p = tf.add_paragraph()
        p.text = " | ".join(str(c) for c in row)
        p.font.size = Pt(10)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def export_grid_excel_bytes(rows: list[list[str]], *, title: str = "Department Report") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31] or "Report"
    for row in rows:
        ws.append(row)
    if rows:
        for cell in ws[1]:
            cell.font = Font(bold=True)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
