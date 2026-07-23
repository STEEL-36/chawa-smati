"""Accounts / finance API."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth
from backend.app.deps import (
    get_accounts_expense_limit_service,
    get_accounts_service,
    get_expense_service,
    get_hr_lookup,
    get_invoice_service,
)
from services.department_reports import (
    DepartmentReportService,
    load_presets,
    save_presets,
)
from services.services import (
    AccountsService,
    AuthService,
    ExpenseLimitService,
    ExpenseService,
    HRService,
    InvoiceService,
)

router = APIRouter(prefix="/accounts", tags=["accounts"])


class AccountIn(BaseModel):
    code: str
    name: str
    account_type: str
    currency: str = "USD"
    notes: str = ""


class JournalLineIn(BaseModel):
    account_id: int
    debit: float = 0
    credit: float = 0
    label: str = ""


class JournalIn(BaseModel):
    reference: str
    date: date
    description: str = ""
    lines: list[JournalLineIn]


class BillIn(BaseModel):
    bill_number: str
    vendor_name: str
    amount: float = Field(gt=0)
    due_date: date | None = None
    notes: str = ""


class BankAccountIn(BaseModel):
    name: str
    bank_name: str
    account_no: str
    currency: str = "USD"
    balance: float = 0


class BankTransactionIn(BaseModel):
    date: date
    description: str
    amount: float = Field(gt=0)
    tx_type: str = Field(pattern="^(credit|debit)$")


class BudgetIn(BaseModel):
    name: str
    amount: float = Field(gt=0)
    period: str = "monthly"
    start_date: date
    end_date: date
    category: str = ""


class AccountDocFromSessionIn(BaseModel):
    session_id: int
    token: str
    title: str = Field(min_length=1)
    agenda: str = "Other"
    notes: str = ""


class AssetIn(BaseModel):
    name: str = Field(min_length=1)
    asset_type: str = "equipment"
    purchase_date: date
    purchase_price: float = Field(gt=0)
    salvage_value: float = 0
    useful_life_years: int = 5
    depreciation_method: str = "straight_line"


@router.get("/chart")
def chart(svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.get_accounts)


@router.post("/chart")
def add_account(body: AccountIn, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.add_account, body.code, body.name, body.account_type, body.currency, body.notes)


@router.get("/journals")
def journals(
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
    page: int | None = Query(None, ge=1),
    page_size: int | None = Query(None, ge=1, le=200),
):
    return api_call(svc.get_journal_entries, page=page, page_size=page_size)


@router.post("/journals")
def post_journal(
    body: JournalIn,
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    lines = [ln.model_dump() for ln in body.lines]
    return api_call(
        svc.create_journal_entry,
        body.reference,
        body.date,
        body.description,
        lines,
        created_by=user.id if user else None,
    )


@router.get("/bills")
def bills(
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
    status: str | None = Query(None),
    page: int | None = Query(None, ge=1),
    page_size: int | None = Query(None, ge=1, le=200),
):
    return api_call(svc.get_bills, status=status, page=page, page_size=page_size)


@router.post("/bills")
def create_bill(
    body: BillIn,
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(
        svc.add_bill,
        body.bill_number,
        body.vendor_name,
        body.amount,
        due_date=body.due_date,
        notes=body.notes,
        created_by=user.id if user else None,
    )


@router.post("/bills/{bill_id}/pay")
def pay_bill(bill_id: int, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    api_call(svc.pay_bill, bill_id)
    return {"message": "Paid"}


@router.get("/bank")
def bank_accounts(svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.get_bank_accounts)


@router.post("/bank")
def create_bank(body: BankAccountIn, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.add_bank_account, body.name, body.bank_name, body.account_no, body.currency, body.balance)


@router.get("/bank/{bank_id}/transactions")
def bank_transactions(
    bank_id: int,
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
    page: int | None = Query(None, ge=1),
    page_size: int | None = Query(None, ge=1, le=200),
):
    return api_call(svc.get_transactions, bank_id, page=page, page_size=page_size)


@router.post("/bank/{bank_id}/transactions")
def create_bank_tx(bank_id: int, body: BankTransactionIn, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.add_bank_transaction, bank_id, body.date, body.description, body.amount, body.tx_type)


@router.post("/bank/transactions/{tx_id}/reconcile")
def reconcile_tx(tx_id: int, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    api_call(svc.reconcile, tx_id)
    return {"message": "Reconciled"}


@router.get("/budgets")
def budgets(svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.get_budgets)


@router.post("/budgets")
def create_budget(
    body: BudgetIn,
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(
        svc.add_budget,
        body.name,
        body.amount,
        body.period,
        body.start_date,
        body.end_date,
        category=body.category,
        created_by=user.id if user else None,
    )


@router.delete("/budgets/{budget_id}")
def delete_budget(budget_id: int, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    api_call(svc.delete_budget, budget_id)
    return {"message": "Deleted"}


@router.get("/reports/profit-loss")
def profit_loss(svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.profit_and_loss)


@router.get("/reports/balance-sheet")
def balance_sheet(svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.balance_sheet)


@router.get("/documents")
def documents(svc: Annotated[AccountsService, Depends(get_accounts_service)], agenda: str | None = Query(None)):
    return api_call(svc.get_documents, agenda)


@router.get("/documents/{doc_id}/download")
def download_document(doc_id: int, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    """Flet accounts_view document download — return file bytes for browser save."""
    import os
    import tempfile

    from fastapi import HTTPException
    from fastapi.responses import Response
    from utils.storage import guess_content_type

    docs = api_call(svc.get_documents)
    row = next((d for d in docs if getattr(d, "id", None) == doc_id), None)
    if not row:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_name = getattr(row, "file_name", None) or "document"
    suffix = os.path.splitext(str(file_name))[1] or ".bin"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp.close()
    try:
        path = api_call(svc.export_document, doc_id, tmp.name)
        with open(path, "rb") as fh:
            data = fh.read()
    except Exception as exc:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        if os.path.exists(tmp.name):
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
    name = str(file_name).replace("/", "-")
    return Response(
        content=data,
        media_type=guess_content_type(name),
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Content-Length": str(len(data)),
            "Cache-Control": "no-store",
        },
    )


@router.post("/documents/from-session")
def register_document(
    body: AccountDocFromSessionIn,
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(
        svc.save_document_from_session,
        body.session_id,
        token=body.token,
        title=body.title,
        agenda=body.agenda,
        notes=body.notes,
        created_by=user.id if user else None,
    )


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: int, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    api_call(svc.delete_document, doc_id)
    return {"message": "Deleted"}


@router.get("/assets")
def assets(svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(svc.get_assets)


class DeptPresetIn(BaseModel):
    name: str = Field(min_length=1)
    category: str = "overview"
    range: str = "30d"
    format: str = "excel"
    dept: int | None = None


@router.get("/department-reports/preview")
def dept_report_preview(
    auth: Annotated[AuthService, Depends(get_current_auth)],
    expenses: Annotated[ExpenseService, Depends(get_expense_service)],
    invoices: Annotated[InvoiceService, Depends(get_invoice_service)],
    accounts: Annotated[AccountsService, Depends(get_accounts_service)],
    hr: Annotated[HRService, Depends(get_hr_lookup)],
    category: str = Query("overview"),
    range: str = Query("30d"),
    dept: int | None = Query(None),
):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace selected")
    currency = getattr(auth.current_profile, "currency", "TZS") if auth.current_profile else "TZS"
    from services.department_reports import resolve_dept_scope

    scoped_dept, is_admin, my_dept_id, _ = resolve_dept_scope(auth, hr, dept)
    svc = DepartmentReportService(oid, expenses=expenses, invoices=invoices, accounts=accounts, hr=hr, currency=currency)
    preview = svc.preview(category=category, range_key=range, department_id=scoped_dept)
    preview["scope"] = {
        "is_admin": is_admin,
        "dept": None if scoped_dept in (None, -1) and is_admin else (None if scoped_dept == -1 else scoped_dept),
        "my_dept_id": my_dept_id,
        "locked": not is_admin,
        "unassigned": scoped_dept == -1,
    }
    return preview


@router.get("/department-reports/export")
def dept_report_export(
    auth: Annotated[AuthService, Depends(get_current_auth)],
    expenses: Annotated[ExpenseService, Depends(get_expense_service)],
    invoices: Annotated[InvoiceService, Depends(get_invoice_service)],
    accounts: Annotated[AccountsService, Depends(get_accounts_service)],
    hr: Annotated[HRService, Depends(get_hr_lookup)],
    category: str = Query("overview"),
    range: str = Query("30d"),
    dept: int | None = Query(None),
    format: str = Query("excel"),
):
    from utils.report_exports import export_csv_bytes, export_docx_bytes, export_grid_excel_bytes, export_pptx_bytes
    from services.department_reports import resolve_dept_scope

    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace selected")
    currency = getattr(auth.current_profile, "currency", "TZS") if auth.current_profile else "TZS"
    scoped_dept, _, _, _ = resolve_dept_scope(auth, hr, dept)
    svc = DepartmentReportService(oid, expenses=expenses, invoices=invoices, accounts=accounts, hr=hr, currency=currency)
    grid = svc.build_rows(category=category, range_key=range, department_id=scoped_dept)
    fmt = format.lower().strip()
    title = f"Department {category} report"

    if fmt == "json":
        return {"rows": grid}

    if fmt in ("word", "docx"):
        content = export_docx_bytes(grid, title=title)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="dept_report.docx"'},
        )

    if fmt in ("ppt", "pptx"):
        content = export_pptx_bytes(grid, title=title)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={"Content-Disposition": 'attachment; filename="dept_report.pptx"'},
        )

    if fmt == "csv":
        dict_rows = [dict(zip(grid[0], row)) for row in grid[1:]] if grid else []
        content = export_csv_bytes(dict_rows)
        return Response(content=content, media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="dept_report.csv"'})

    content = export_grid_excel_bytes(grid, title=title)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="dept_report.xlsx"'},
    )


@router.get("/department-reports/presets")
def dept_presets(auth: Annotated[AuthService, Depends(get_current_auth)]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace selected")
    return load_presets(oid)


@router.post("/department-reports/presets")
def save_dept_preset(body: DeptPresetIn, auth: Annotated[AuthService, Depends(get_current_auth)]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace selected")
    items = load_presets(oid)
    preset_id = max([int(p.get("id", 0)) for p in items] + [0]) + 1
    entry = {
        "id": preset_id,
        "name": body.name,
        "category": body.category,
        "range": body.range,
        "format": body.format,
        "dept": body.dept,
    }
    items.append(entry)
    save_presets(oid, items)
    return entry


@router.delete("/department-reports/presets/{preset_id}")
def delete_dept_preset(preset_id: int, auth: Annotated[AuthService, Depends(get_current_auth)]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace selected")
    items = [p for p in load_presets(oid) if int(p.get("id", 0)) != int(preset_id)]
    save_presets(oid, items)
    return {"message": "Deleted"}


@router.post("/assets")
def add_asset(body: AssetIn, svc: Annotated[AccountsService, Depends(get_accounts_service)]):
    return api_call(
        svc.add_asset,
        body.name,
        body.asset_type,
        body.purchase_date,
        body.purchase_price,
        salvage_value=body.salvage_value,
        useful_life_years=body.useful_life_years,
        method=body.depreciation_method,
    )


# ── Expense claims review (Flet Accounts tab — accountant without manager/hr) ─


@router.get("/claims")
def accounts_claims(
    auth: Annotated[AuthService, Depends(get_current_auth)],
    hr: Annotated[HRService, Depends(get_hr_lookup)],
    status: str | None = Query("draft"),
):
    """List claims for Accounts review. Requires accounts module (via get_accounts_service pattern)."""
    from backend.app.core.serialize import to_jsonable
    from utils.security import require_module_access

    try:
        require_module_access(auth, "accounts")
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    rows = api_call(hr.get_claims, status=status) or []
    names = {
        int(e.id): (getattr(e, "full_name", None) or f"#{e.id}")
        for e in (hr.get_employees(None) or [])
        if getattr(e, "id", None) is not None
    }
    out = []
    for c in rows:
        row = to_jsonable(c) if not isinstance(c, dict) else dict(c)
        if isinstance(row, dict):
            eid = row.get("employee_id")
            row["employee_name"] = names.get(int(eid), f"#{eid}") if eid is not None else "—"
            out.append(row)
    return out


@router.post("/claims/{claim_id}/approve")
def accounts_approve_claim(
    claim_id: int,
    auth: Annotated[AuthService, Depends(get_current_auth)],
    hr: Annotated[HRService, Depends(get_hr_lookup)],
):
    from utils.security import require_module_access

    try:
        require_module_access(auth, "accounts")
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    role = str(getattr(auth.current_user, "role", "") or "").lower()
    if role not in ("admin", "manager", "accountant"):
        raise HTTPException(status_code=403, detail="Only admin, manager, or accountant can approve claims.")
    user = auth.current_user
    api_call(hr.approve_claim, claim_id, user.id if user else None)
    return {"message": "Approved"}


@router.post("/claims/{claim_id}/reject")
def accounts_reject_claim(
    claim_id: int,
    auth: Annotated[AuthService, Depends(get_current_auth)],
    hr: Annotated[HRService, Depends(get_hr_lookup)],
):
    from utils.security import require_module_access

    try:
        require_module_access(auth, "accounts")
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    role = str(getattr(auth.current_user, "role", "") or "").lower()
    if role not in ("admin", "manager", "accountant"):
        raise HTTPException(status_code=403, detail="Only admin, manager, or accountant can reject claims.")
    api_call(hr.reject_claim, claim_id)
    return {"message": "Rejected"}


@router.get("/staff-directory")
def accounts_staff_directory(
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    """Minimal user list for expense-limit picker — accounts module, not users module."""
    from utils.security import require_module_access

    try:
        require_module_access(auth, "accounts")
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    from backend.app.deps import get_user_lookup
    from backend.app.core.serialize import to_jsonable

    users = get_user_lookup(auth).get_all_users() or []
    return [
        {
            "id": getattr(u, "id", None),
            "full_name": getattr(u, "full_name", None) or getattr(u, "email", ""),
            "email": getattr(u, "email", ""),
            "role": getattr(u, "role", ""),
        }
        for u in users
    ]


class ExpenseLimitIn(BaseModel):
    category: str = "all"
    daily: float = 0
    monthly: float = 0
    yearly: float = 0
    role: str | None = None
    user_id: int | None = None


@router.get("/expense-limits")
def accounts_expense_limits(
    svc: Annotated[ExpenseLimitService, Depends(get_accounts_expense_limit_service)],
):
    """Flet Accounts: accountants manage expense limits without users module."""
    return api_call(svc.get_all)


@router.post("/expense-limits")
def accounts_set_expense_limit(
    body: ExpenseLimitIn,
    svc: Annotated[ExpenseLimitService, Depends(get_accounts_expense_limit_service)],
):
    return api_call(
        svc.set_limit,
        category=body.category,
        daily=body.daily,
        monthly=body.monthly,
        yearly=body.yearly,
        role=body.role,
        user_id=body.user_id,
    )


@router.delete("/expense-limits/{limit_id}")
def accounts_delete_expense_limit(
    limit_id: int,
    svc: Annotated[ExpenseLimitService, Depends(get_accounts_expense_limit_service)],
):
    api_call(svc.delete_limit, limit_id)
    return {"message": "Deleted"}


@router.get("/trial-balance")
def get_trial_balance(
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
):
    return api_call(svc.get_trial_balance)


@router.get("/aging/receivable")
def get_ar_aging(
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
):
    return api_call(svc.get_ar_aging)


@router.get("/aging/payable")
def get_ap_aging(
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
):
    return api_call(svc.get_ap_aging)


@router.get("/cash-flow")
def get_cash_flow_statement(
    svc: Annotated[AccountsService, Depends(get_accounts_service)],
):
    return api_call(svc.get_cash_flow_statement)
