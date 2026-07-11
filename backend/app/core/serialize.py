"""Convert service-layer objects to JSON-serializable structures."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from enum import Enum

from utils.pagination import Page


def to_jsonable(obj, *, extra_fields: dict | None = None):
    if obj is None:
        return None
    if isinstance(obj, Page):
        return {
            "items": [to_jsonable(i) for i in obj.items],
            "total": obj.total,
            "page": obj.page,
            "page_size": obj.page_size,
            "total_pages": obj.total_pages,
            "has_prev": obj.has_prev,
            "has_next": obj.has_next,
        }
    if is_dataclass(obj):
        data = asdict(obj)
        for key in (
            "margin", "is_low_stock", "role_label", "total", "subtotal",
            "total_revenue", "total_cost", "profit",
            "discount_amount", "vat_amount", "net_subtotal", "line_total",
        ):
            if hasattr(obj, key):
                try:
                    data[key] = getattr(obj, key)
                except Exception:
                    pass
        # InvoiceLine.subtotal is the Flet line total — expose as line_total for UI
        if "subtotal" in data and "line_total" not in data:
            data["line_total"] = data["subtotal"]
        if extra_fields:
            data.update(extra_fields)
        return {k: to_jsonable(v) for k, v in data.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(i) for i in obj]
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Enum):
        return obj.value
    return obj
