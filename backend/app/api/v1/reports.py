"""Reports API."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import require_module
from backend.app.deps import (
    get_accounts_service,
    get_expense_service,
    get_inventory_service,
    get_reporting_service,
    get_sales_service,
)
from database.db import ReportRecordRow, ReportRunRow, get_session
from services.reporting import ReportingService, build_report_metadata, canonical_report_row
from services.services import AccountsService, AuthService, ExpenseService, InventoryService, SalesService

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportPersistIn(BaseModel):
    metadata: dict[str, Any]
    rows: list[dict[str, Any]]


class ReportGenerateIn(BaseModel):
    family: str = "sales"
    report_type: str = "summary"
    export_format: str = "excel"


class BusinessReportIn(BaseModel):
    module: str = "all"
    range: str = "30d"
    dept: str | None = None
    format: str = "excel"
    page: int = 1
    page_size: int = 25
    persist: bool = True


class BusinessPresetIn(BaseModel):
    name: str = Field(min_length=1)
    module: str = "all"
    range: str = "30d"
    format: str = "excel"
    dept: str = "all"


def _list_runs(org_id: int | None, limit: int = 50) -> list[dict]:
    with get_session() as db:
        q = db.query(ReportRunRow).order_by(ReportRunRow.generated_at.desc())
        if org_id:
            q = q.filter_by(organization_id=org_id)
        rows = q.limit(limit).all()
        return [
            {
                "id": r.id,
                "run_uuid": r.run_uuid,
                "report_family": r.report_family,
                "report_type": r.report_type,
                "report_name": r.report_name,
                "export_format": r.export_format,
                "row_count": r.row_count,
                "file_name": r.file_name,
                "generated_at": r.generated_at.isoformat() if r.generated_at else None,
            }
            for r in rows
        ]


def _build_rows(
    family: str,
    auth: AuthService,
    sales: SalesService,
    inventory: InventoryService,
    expenses: ExpenseService,
    accounts: AccountsService,
) -> list[dict[str, Any]]:
    family = (family or "sales").strip().lower()
    profile = auth.current_profile
    currency = getattr(profile, "currency", "TZS") if profile else "TZS"
    rows: list[dict[str, Any]] = []

    if family == "sales":
        page = api_call(sales.get_page, page=1, page_size=500)
        for item in page.get("items", []):
            rows.append(canonical_report_row(
                report_family="sales",
                report_type="sale",
                source_module="sales",
                record_type="sale",
                record_id=str(item.get("id", "")),
                item_name=str(item.get("product_name", "")),
                quantity=float(item.get("quantity", 0) or 0),
                amount=float(item.get("total_revenue", 0) or 0),
                currency=currency,
                status="posted",
            ))
    elif family == "inventory":
        page = api_call(inventory.get_page, page=1, page_size=500)
        for item in page.get("items", []):
            rows.append(canonical_report_row(
                report_family="inventory",
                report_type="stock",
                source_module="inventory",
                record_type="product",
                record_id=str(item.get("id", "")),
                item_name=str(item.get("name", "")),
                qty_in_stock=float(item.get("stock", 0) or 0),
                min_stock=float(item.get("min_stock", 0) or 0),
                amount=float(item.get("price", 0) or 0),
                currency=currency,
            ))
    elif family == "finance":
        pl = api_call(accounts.profit_and_loss)
        for label, amount in (pl or {}).items():
            rows.append(canonical_report_row(
                report_family="finance",
                report_type="profit_loss",
                source_module="accounts",
                record_type="line",
                reference=str(label),
                amount=float(amount or 0),
                currency=currency,
            ))
    elif family in ("expenses", "expense"):
        page = api_call(expenses.get_page, page=1, page_size=500)
        for item in page.get("items", []):
            rows.append(canonical_report_row(
                report_family="expenses",
                report_type="expense",
                source_module="expenses",
                record_type="expense",
                record_id=str(item.get("id", "")),
                category=str(item.get("category", "")),
                amount=float(item.get("amount", 0) or 0),
                currency=currency,
                status=str(item.get("status", "")),
            ))
    elif family in ("hr", "executive"):
        # Flet HR & Approvals / Executive — claims + leave snapshot via HR service when available
        try:
            from backend.app.deps import get_hr_service as _ghs  # noqa: F401
        except Exception:
            pass
        # Fallback: sales + expenses summary lines for executive
        if family == "executive":
            sp = api_call(sales.get_page, page=1, page_size=50)
            ep = api_call(expenses.get_page, page=1, page_size=50)
            rows.append(canonical_report_row(
                report_family="executive",
                report_type="summary",
                source_module="dashboard",
                record_type="kpi",
                reference="sales_count",
                amount=float(len(sp.get("items", []))),
                currency=currency,
            ))
            rows.append(canonical_report_row(
                report_family="executive",
                report_type="summary",
                source_module="dashboard",
                record_type="kpi",
                reference="expense_count",
                amount=float(len(ep.get("items", []))),
                currency=currency,
            ))
        else:
            page = api_call(expenses.get_page, page=1, page_size=200)
            for item in page.get("items", []):
                rows.append(canonical_report_row(
                    report_family="hr",
                    report_type="expense_proxy",
                    source_module="expenses",
                    record_type="expense",
                    record_id=str(item.get("id", "")),
                    category=str(item.get("category", "")),
                    amount=float(item.get("amount", 0) or 0),
                    currency=currency,
                ))
    elif family == "documents":
        rows.append(canonical_report_row(
            report_family="documents",
            report_type="register",
            source_module="documents",
            record_type="note",
            reference="document_register",
            amount=0,
            currency=currency,
            status="see_documents_module",
        ))
    else:
        page = api_call(expenses.get_page, page=1, page_size=500)
        for item in page.get("items", []):
            rows.append(canonical_report_row(
                report_family="expenses",
                report_type="expense",
                source_module="expenses",
                record_type="expense",
                record_id=str(item.get("id", "")),
                category=str(item.get("category", "")),
                amount=float(item.get("amount", 0) or 0),
                currency=currency,
                status=str(item.get("status", "")),
            ))
    return rows


@router.get("/runs")
def list_runs(
    auth: Annotated[AuthService, Depends(require_module("manager"))],
    limit: int = Query(50, ge=1, le=200),
):
    return _list_runs(auth.organization_id, limit=limit)


@router.post("/generate")
def generate_report(
    body: ReportGenerateIn,
    auth: Annotated[AuthService, Depends(require_module("manager"))],
    svc: Annotated[ReportingService, Depends(get_reporting_service)],
    sales: Annotated[SalesService, Depends(get_sales_service)],
    inventory: Annotated[InventoryService, Depends(get_inventory_service)],
    expenses: Annotated[ExpenseService, Depends(get_expense_service)],
    accounts: Annotated[AccountsService, Depends(get_accounts_service)],
):
    rows = _build_rows(body.family, auth, sales, inventory, expenses, accounts)
    metadata = build_report_metadata(
        auth,
        report_family=body.family,
        report_type=body.report_type,
        report_name=f"{body.family.title()} {body.report_type.title()}",
        export_format=body.export_format,
    )
    run_id = svc.persist_report(metadata, rows)
    return {"run_id": run_id, "row_count": len(rows), "metadata": metadata}


@router.post("/persist")
def persist_report(
    body: ReportPersistIn,
    auth: Annotated[AuthService, Depends(require_module("manager"))],
    svc: Annotated[ReportingService, Depends(get_reporting_service)],
):
    try:
        return {"run_id": svc.persist_report(body.metadata, body.rows)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/runs/{run_id}/export")
def export_run(
    run_id: int,
    auth: Annotated[AuthService, Depends(require_module("manager"))],
    format: str = Query("csv"),
):
    from utils.report_exports import export_csv_bytes, export_excel_bytes, export_pdf_bytes, rows_from_records

    oid = auth.organization_id
    with get_session() as db:
        run = db.get(ReportRunRow, run_id)
        if not run or (oid and run.organization_id != oid):
            raise HTTPException(status_code=404, detail="Report run not found")
        records = (
            db.query(ReportRecordRow)
            .filter_by(report_run_id=run_id)
            .order_by(ReportRecordRow.row_index)
            .all()
        )
    rows = rows_from_records(records)
    fmt = format.lower().strip()

    if fmt == "json":
        return {"run_id": run_id, "rows": rows}

    if fmt in ("xlsx", "excel"):
        content = export_excel_bytes(rows, title=run.report_name or "Report")
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="report_{run_id}.xlsx"'},
        )

    if fmt == "pdf":
        content = export_pdf_bytes(rows, title=run.report_name or "Report")
        return Response(
            content=content,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="report_{run_id}.pdf"'},
        )

    content = export_csv_bytes(rows)
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="report_{run_id}.csv"'},
    )


# ── Flet Settings `show_reports` business engine ──────────────────────────────


@router.get("/business/preview")
def business_preview(
    auth: Annotated[AuthService, Depends(require_module("manager"))],
    module: str = Query("all"),
    range: str = Query("30d"),
    dept: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    from services.business_reports import BusinessReportService

    svc = BusinessReportService(auth)
    built = svc.build(module=module, range_key=range, dept=dept, page=page, page_size=page_size)
    # Drop heavy analytics from preview payload (grid is enough for UI)
    built.pop("analytics", None)
    return built


@router.post("/business/export")
def business_export(
    body: BusinessReportIn,
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    from services.business_reports import BusinessReportService
    from utils.report_exports import (
        export_csv_bytes,
        export_docx_bytes,
        export_grid_excel_bytes,
        export_pptx_bytes,
    )

    svc = BusinessReportService(auth)
    built = svc.build(
        module=body.module,
        range_key=body.range,
        dept=body.dept,
        page=1,
        page_size=10000,
    )
    fmt = (body.format or "excel").strip().lower()
    run_id = None
    if body.persist:
        run_id = svc.persist_and_export_meta(built, fmt)
    grid = built.get("grid") or []
    title = str(built.get("module_label") or "Business Report")
    if fmt in ("word", "docx"):
        content = export_docx_bytes(grid, title=title)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="business_report_{run_id or "live"}.docx"',
                "X-Report-Run-Id": str(run_id or ""),
            },
        )
    if fmt in ("powerpoint", "pptx", "ppt"):
        content = export_pptx_bytes(grid, title=title)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={
                "Content-Disposition": f'attachment; filename="business_report_{run_id or "live"}.pptx"',
                "X-Report-Run-Id": str(run_id or ""),
            },
        )
    if fmt in ("excel", "xlsx"):
        content = export_grid_excel_bytes(grid, title=title)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="business_report_{run_id or "live"}.xlsx"',
                "X-Report-Run-Id": str(run_id or ""),
            },
        )
    if fmt == "json":
        return {
            "run_id": run_id,
            "metadata": {
                "module": built.get("module"),
                "range": built.get("range"),
                "department": built.get("dept"),
                "stats": built.get("stats"),
            },
            "headers": built.get("headers"),
            "rows": grid,
            "analytics": built.get("analytics"),
        }
    # csv — Flet uses canonical analytics for CSV
    content = export_csv_bytes(built.get("analytics") or [])
    return Response(
        content=content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="business_report_{run_id or "live"}.csv"',
            "X-Report-Run-Id": str(run_id or ""),
        },
    )


@router.get("/business/presets")
def list_business_presets(auth: Annotated[AuthService, Depends(require_module("manager"))]):
    from services.business_reports import load_business_presets

    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    return load_business_presets(int(oid))


@router.post("/business/presets")
def save_business_preset(
    body: BusinessPresetIn,
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    from services.business_reports import load_business_presets, save_business_presets
    from datetime import datetime
    import uuid

    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    presets = load_business_presets(int(oid))
    preset = {
        "id": uuid.uuid4().hex[:10],
        "name": body.name.strip(),
        "module": body.module,
        "range": body.range,
        "format": body.format,
        "dept": body.dept,
        "updated_at": datetime.now().isoformat(),
    }
    presets.append(preset)
    save_business_presets(int(oid), presets)
    return preset


@router.delete("/business/presets/{preset_id}")
def delete_business_preset(
    preset_id: str,
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    from services.business_reports import load_business_presets, save_business_presets

    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    presets = [p for p in load_business_presets(int(oid)) if str(p.get("id")) != str(preset_id)]
    save_business_presets(int(oid), presets)
    return {"message": "Deleted"}
