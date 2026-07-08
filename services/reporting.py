import csv
import io
import json
import re
import uuid
from datetime import date, datetime, timezone
from typing import Any

from database.db import ReportRecordRow, ReportRunRow, get_session


CANONICAL_REPORT_HEADERS = [
    "report_family",
    "report_type",
    "report_name",
    "workspace_id",
    "workspace_name",
    "department_id",
    "department_name",
    "source_module",
    "record_type",
    "record_id",
    "reference",
    "event_timestamp",
    "event_date",
    "due_date",
    "period_label",
    "actor_user_id",
    "actor_name",
    "owner_name",
    "status",
    "category",
    "currency",
    "amount",
    "quantity",
    "qty_in_stock",
    "initial_stock",
    "min_stock",
    "debit_total",
    "credit_total",
    "metric_value",
    "item_name",
    "customer_name",
    "vendor_name",
    "employee_name",
    "document_title",
    "opportunity_title",
    "contact_name",
    "notes",
]

_TEXT_FIELDS = {
    "report_family",
    "report_type",
    "report_name",
    "workspace_name",
    "department_name",
    "source_module",
    "record_type",
    "record_id",
    "reference",
    "period_label",
    "actor_name",
    "owner_name",
    "status",
    "category",
    "currency",
    "item_name",
    "customer_name",
    "vendor_name",
    "employee_name",
    "document_title",
    "opportunity_title",
    "contact_name",
    "notes",
}
_FLOAT_FIELDS = {
    "amount",
    "quantity",
    "qty_in_stock",
    "initial_stock",
    "min_stock",
    "debit_total",
    "credit_total",
    "metric_value",
}
_INT_FIELDS = {"workspace_id", "department_id", "actor_user_id"}
_DATE_FIELDS = {"event_date", "due_date"}


def _coerce_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        dt = datetime.combine(value, datetime.min.time())
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        raw = raw.replace("Z", "+00:00")
        raw = raw.replace("T", " ")
        for candidate in (raw, raw[:19], raw[:16], raw[:10]):
            try:
                if len(candidate) <= 10:
                    d = date.fromisoformat(candidate)
                    dt = datetime.combine(d, datetime.min.time())
                else:
                    dt = datetime.fromisoformat(candidate)
                break
            except Exception:
                dt = None
        else:
            return None
    else:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _coerce_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        raw = raw.replace("Z", "+00:00")
        raw = raw.replace("T", " ")
        try:
            if len(raw) <= 10:
                return date.fromisoformat(raw)
            return datetime.fromisoformat(raw).date()
        except Exception:
            return None
    return None


def _coerce_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        raw = re.sub(r"[^0-9.\-]", "", raw.replace(",", ""))
        if not raw or raw in {"-", ".", "-."}:
            return None
        try:
            return float(raw)
        except Exception:
            return None
    return None


def _coerce_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except Exception:
        return None


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _json_default(value: Any):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def canonical_report_row(**values: Any) -> dict[str, Any]:
    row = {k: "" for k in CANONICAL_REPORT_HEADERS}
    row.update(
        {
            "workspace_id": None,
            "department_id": None,
            "actor_user_id": None,
            "amount": None,
            "quantity": None,
            "qty_in_stock": None,
            "initial_stock": None,
            "min_stock": None,
            "debit_total": None,
            "credit_total": None,
            "metric_value": None,
            "event_timestamp": "",
            "event_date": "",
            "due_date": "",
        }
    )
    event_dt = _coerce_datetime(values.pop("event_timestamp", values.pop("event_timestamp_utc", None)))
    due_dt = _coerce_date(values.pop("due_date", None))
    for key, value in values.items():
        if key not in row:
            continue
        if key in _TEXT_FIELDS:
            row[key] = _text(value)
        elif key in _FLOAT_FIELDS:
            row[key] = _coerce_float(value)
        elif key in _INT_FIELDS:
            row[key] = _coerce_int(value)
        elif key in _DATE_FIELDS:
            row[key] = _coerce_date(value).isoformat() if _coerce_date(value) else ""
        else:
            row[key] = value
    if event_dt is not None:
        row["event_timestamp"] = event_dt.isoformat(sep=" ", timespec="seconds")
        if not row.get("event_date"):
            row["event_date"] = event_dt.date().isoformat()
    if due_dt is not None:
        row["due_date"] = due_dt.isoformat()
    return row


def analytics_rows_to_csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CANONICAL_REPORT_HEADERS)
    for row in rows:
        writer.writerow([_csv_value(row.get(h, "")) for h in CANONICAL_REPORT_HEADERS])
    return buf.getvalue().encode("utf-8")


def analytics_run_to_json_bytes(metadata: dict[str, Any], rows: list[dict[str, Any]]) -> bytes:
    payload = {
        "metadata": metadata,
        "headers": CANONICAL_REPORT_HEADERS,
        "rows": rows,
    }
    return json.dumps(payload, indent=2, ensure_ascii=True, default=_json_default).encode("utf-8")


def _csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def build_report_metadata(
    auth: Any,
    *,
    report_family: str,
    report_type: str,
    report_name: str,
    export_format: str,
    filters: dict[str, Any] | None = None,
    department_name: str = "",
    file_name: str = "",
) -> dict[str, Any]:
    profile = getattr(auth, "current_profile", None)
    user = getattr(auth, "current_user", None)
    generated_at = datetime.now()
    return {
        "run_uuid": uuid.uuid4().hex,
        "report_family": _text(report_family).strip().lower(),
        "report_type": _text(report_type).strip().lower(),
        "report_name": _text(report_name).strip() or "Report",
        "export_format": _text(export_format).strip().lower() or "excel",
        "workspace_id": getattr(auth, "organization_id", None),
        "workspace_name": _text(getattr(profile, "business_name", "") or ""),
        "generated_by": getattr(user, "id", None),
        "generated_by_name": _text(getattr(user, "full_name", "") or ""),
        "department_name": _text(department_name),
        "filters": filters or {},
        "file_name": _text(file_name),
        "generated_at": generated_at,
    }


def build_export_file_name(report_family: str, report_type: str, ext: str) -> str:
    def _slug(v: str) -> str:
        s = re.sub(r"[^a-z0-9]+", "_", (v or "report").strip().lower()).strip("_")
        return s or "report"

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return f"{_slug(report_family)}_{_slug(report_type)}_{stamp}{ext}"


class ReportingService:
    def __init__(self, auth: Any):
        self._auth = auth

    def persist_report(
        self,
        metadata: dict[str, Any],
        rows: list[dict[str, Any]],
        *,
        file_name: str = "",
        summary: dict[str, Any] | None = None,
    ) -> int:
        with get_session() as db:
            run = ReportRunRow(
                run_uuid=_text(metadata.get("run_uuid")) or uuid.uuid4().hex,
                organization_id=_coerce_int(metadata.get("workspace_id")),
                generated_by=_coerce_int(metadata.get("generated_by")),
                report_family=_text(metadata.get("report_family")),
                report_type=_text(metadata.get("report_type")),
                export_format=_text(metadata.get("export_format")) or "excel",
                report_name=_text(metadata.get("report_name")) or "Report",
                workspace_name=_text(metadata.get("workspace_name")),
                department_name=_text(metadata.get("department_name")),
                filters_json=json.dumps(metadata.get("filters") or {}, ensure_ascii=True, default=_json_default),
                summary_json=json.dumps(summary or {}, ensure_ascii=True, default=_json_default),
                row_count=max(0, len(rows)),
                file_name=_text(file_name or metadata.get("file_name")),
                generated_at=_coerce_datetime(metadata.get("generated_at")) or datetime.now(),
            )
            db.add(run)
            db.flush()
            for idx, row in enumerate(rows):
                payload = canonical_report_row(**row)
                db.add(
                    ReportRecordRow(
                        report_run_id=run.id,
                        row_index=idx,
                        report_family=_text(payload.get("report_family")),
                        report_type=_text(payload.get("report_type")),
                        source_module=_text(payload.get("source_module")),
                        record_type=_text(payload.get("record_type")),
                        record_id=_text(payload.get("record_id")),
                        reference=_text(payload.get("reference")),
                        event_timestamp=_coerce_datetime(payload.get("event_timestamp")),
                        event_date=_coerce_date(payload.get("event_date")),
                        due_date=_coerce_date(payload.get("due_date")),
                        period_label=_text(payload.get("period_label")),
                        actor_user_id=_coerce_int(payload.get("actor_user_id")),
                        actor_name=_text(payload.get("actor_name")),
                        owner_name=_text(payload.get("owner_name")),
                        status=_text(payload.get("status")),
                        category=_text(payload.get("category")),
                        currency=_text(payload.get("currency")),
                        amount=_coerce_float(payload.get("amount")),
                        quantity=_coerce_float(payload.get("quantity")),
                        qty_in_stock=_coerce_float(payload.get("qty_in_stock")),
                        initial_stock=_coerce_float(payload.get("initial_stock")),
                        min_stock=_coerce_float(payload.get("min_stock")),
                        debit_total=_coerce_float(payload.get("debit_total")),
                        credit_total=_coerce_float(payload.get("credit_total")),
                        metric_value=_coerce_float(payload.get("metric_value")),
                        item_name=_text(payload.get("item_name")),
                        customer_name=_text(payload.get("customer_name")),
                        vendor_name=_text(payload.get("vendor_name")),
                        employee_name=_text(payload.get("employee_name")),
                        document_title=_text(payload.get("document_title")),
                        opportunity_title=_text(payload.get("opportunity_title")),
                        contact_name=_text(payload.get("contact_name")),
                        notes=_text(payload.get("notes")),
                        payload_json=json.dumps(payload, ensure_ascii=True, default=_json_default),
                    )
                )
            db.commit()
            return int(run.id or 0)
