"""
Configurable document templates → PDF (reuses ReportLab stack like invoices).

When no tenant template exists, callers fall back to existing invoice PDF.
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUTPUT_DIR = os.path.join("uploads", "platform_documents")


def _safe_name(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", (s or "doc")[:80]) or "doc"


def render_document_pdf(
    *,
    org_id: int,
    kind: str,
    title: str,
    template: dict[str, Any] | None,
    context: dict[str, Any] | None = None,
    branding: dict[str, Any] | None = None,
) -> str:
    """
    Generate a simple PDF from template metadata + context.
    Returns absolute/relative file path.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    ctx = dict(context or {})
    brand = dict(branding or {})
    tpl = dict(template or {})
    header = str(tpl.get("header") or brand.get("brand_name") or "Document")
    footer = str(tpl.get("footer") or f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    body_html = str(tpl.get("body_html") or "")
    # Very light placeholder substitution: {{key}}
    for k, v in ctx.items():
        body_html = body_html.replace("{{" + str(k) + "}}", str(v))
        header = header.replace("{{" + str(k) + "}}", str(v))
        footer = footer.replace("{{" + str(k) + "}}", str(v))

    fname = f"org{org_id}_{_safe_name(kind)}_{datetime.now().strftime('%Y%m%d%H%M%S')}.pdf"
    path = os.path.join(OUTPUT_DIR, fname)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#1F2937"),
        spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "DocBody",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#374151"),
    )
    muted = ParagraphStyle(
        "DocMuted",
        parent=styles["Normal"],
        fontSize=8,
        textColor=colors.HexColor("#6B7280"),
    )

    doc = SimpleDocTemplate(
        path,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    story = []
    story.append(Paragraph(header.replace("\n", "<br/>"), muted))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph((title or kind.replace("_", " ").title()), title_style))
    if body_html.strip():
        # Strip tags lightly for Paragraph safety
        text = re.sub(r"<br\s*/?>", "\n", body_html, flags=re.I)
        text = re.sub(r"<[^>]+>", "", text)
        for para in text.split("\n"):
            if para.strip():
                story.append(Paragraph(para.strip(), body_style))
                story.append(Spacer(1, 2 * mm))
    else:
        # Default structured block from context
        rows = [["Field", "Value"]]
        for k, v in ctx.items():
            rows.append([str(k), str(v)[:200]])
        if len(rows) == 1:
            rows.append(["Kind", kind])
            rows.append(["Organization", str(org_id)])
        table = Table(rows, colWidths=[50 * mm, 120 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4B5563")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(table)
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph(footer.replace("\n", "<br/>"), muted))
    doc.build(story)
    return path
