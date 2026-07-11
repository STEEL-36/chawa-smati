"""HR API — full parity with legacy Flet hr_view."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth
from backend.app.deps import get_hr_service
from services.services import AuthService, HRService

router = APIRouter(prefix="/hr", tags=["hr"])


class EmployeeIn(BaseModel):
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    email: str
    phone: str = ""
    department_id: int | None = None
    job_title: str = ""
    salary: float = 0
    hire_date: date | None = None


class DepartmentIn(BaseModel):
    name: str = Field(min_length=1)


class ContractIn(BaseModel):
    employee_id: int
    type: str = Field(min_length=1)
    start_date: date
    salary: float = 0
    end_date: date | None = None
    notes: str = ""


class AttendanceIn(BaseModel):
    employee_id: int
    date: date
    check_in: datetime | None = None
    check_out: datetime | None = None
    status: str = "present"
    notes: str = ""


class LeaveRequestIn(BaseModel):
    employee_id: int
    leave_type_id: int
    start_date: date
    end_date: date
    reason: str = ""


class PayrollIn(BaseModel):
    period: str = Field(min_length=1)


class JobPostingIn(BaseModel):
    title: str = Field(min_length=1)
    description: str = ""
    requirements: str = ""
    department_id: int | None = None


class ApplicantIn(BaseModel):
    name: str = Field(min_length=1)
    email: str
    phone: str = ""
    notes: str = ""


class ApplicantStageIn(BaseModel):
    stage: str = Field(min_length=1)


class AppraisalIn(BaseModel):
    employee_id: int
    period: str = Field(min_length=1)
    score: float
    feedback: str = ""


class ClaimIn(BaseModel):
    employee_id: int
    title: str = Field(min_length=1)
    amount: float
    category: str = "Other"
    claim_date: date
    receipt_note: str = ""


@router.get("/employees")
def employees(
    svc: Annotated[HRService, Depends(get_hr_service)],
    status: str = Query("active"),
):
    return api_call(svc.get_employees, status)


@router.patch("/employees/{employee_id}")
def update_employee(
    employee_id: int,
    body: EmployeeIn,
    svc: Annotated[HRService, Depends(get_hr_service)],
):
    return api_call(
        svc.update_employee,
        employee_id,
        first_name=body.first_name,
        last_name=body.last_name,
        email=body.email,
        phone=body.phone,
        department_id=body.department_id,
        job_title=body.job_title,
        salary=body.salary,
        hire_date=body.hire_date,
    )


@router.post("/employees")
def add_employee(body: EmployeeIn, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(
        svc.add_employee,
        body.first_name,
        body.last_name,
        body.email,
        phone=body.phone,
        department_id=body.department_id,
        job_title=body.job_title,
        hire_date=body.hire_date or date.today(),
        salary=body.salary,
    )


@router.post("/employees/{employee_id}/terminate")
def terminate_employee(employee_id: int, svc: Annotated[HRService, Depends(get_hr_service)]):
    api_call(svc.terminate, employee_id)
    return {"message": "Employee terminated"}


@router.get("/departments")
def departments(svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(svc.get_departments)


@router.post("/departments")
def add_department(body: DepartmentIn, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(svc.add_department, body.name)


@router.delete("/departments/{department_id}")
def delete_department(department_id: int, svc: Annotated[HRService, Depends(get_hr_service)]):
    api_call(svc.delete_department, department_id)
    return {"message": "Department deleted"}


def _emp_name_map(svc: HRService) -> dict[int, str]:
    return {
        int(e.id): (getattr(e, "full_name", None) or f"{getattr(e, 'first_name', '')} {getattr(e, 'last_name', '')}".strip() or f"#{e.id}")
        for e in (svc.get_employees(None) or [])
        if getattr(e, "id", None) is not None
    }


@router.get("/contracts")
def contracts(
    svc: Annotated[HRService, Depends(get_hr_service)],
    employee_id: int | None = Query(None),
):
    from backend.app.core.serialize import to_jsonable

    if employee_id:
        return api_call(svc.get_contracts, employee_id)
    emps = svc.get_employees(None)
    out = []
    for emp in emps:
        for c in svc.get_contracts(emp.id):
            row = to_jsonable(c)
            if isinstance(row, dict):
                row["employee_name"] = emp.full_name
            out.append(row)
    out.sort(key=lambda r: str((r or {}).get("start_date") or ""), reverse=True)
    return out


@router.post("/contracts")
def add_contract(body: ContractIn, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(
        svc.add_contract,
        body.employee_id,
        body.type,
        body.start_date,
        body.salary,
        end_date=body.end_date,
        notes=body.notes,
    )


@router.get("/attendance")
def attendance(
    svc: Annotated[HRService, Depends(get_hr_service)],
    employee_id: int | None = Query(None),
    month: str | None = Query(None),
):
    from backend.app.core.serialize import to_jsonable

    rows = api_call(svc.get_attendance, employee_id=employee_id, month=month) or []
    names = _emp_name_map(svc)
    out = []
    for a in rows:
        row = to_jsonable(a) if not isinstance(a, dict) else dict(a)
        if isinstance(row, dict):
            eid = row.get("employee_id")
            row["employee_name"] = names.get(int(eid), f"#{eid}") if eid is not None else "—"
            # Normalize legacy half_day → Flet half-day
            if str(row.get("status") or "") == "half_day":
                row["status"] = "half-day"
            out.append(row)
    return out[:30] if not month else out


@router.post("/attendance")
def log_attendance(body: AttendanceIn, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(
        svc.log_attendance,
        body.employee_id,
        body.date,
        check_in=body.check_in,
        check_out=body.check_out,
        status=body.status,
        notes=body.notes,
    )


@router.get("/leave-types")
def leave_types(svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(svc.get_leave_types)


@router.get("/leave-requests")
def leave_requests(
    svc: Annotated[HRService, Depends(get_hr_service)],
    employee_id: int | None = Query(None),
    status: str | None = Query(None),
):
    from backend.app.core.serialize import to_jsonable

    rows = api_call(svc.get_leave_requests, employee_id=employee_id, status=status) or []
    names = _emp_name_map(svc)
    type_map = {
        int(t.id): str(getattr(t, "name", "") or f"Type #{t.id}")
        for t in (svc.get_leave_types() or [])
        if getattr(t, "id", None) is not None
    }
    out = []
    for r in rows:
        row = to_jsonable(r) if not isinstance(r, dict) else dict(r)
        if isinstance(row, dict):
            eid = row.get("employee_id")
            lid = row.get("leave_type_id")
            row["employee_name"] = names.get(int(eid), f"#{eid}") if eid is not None else "—"
            row["leave_type_name"] = type_map.get(int(lid), f"#{lid}") if lid is not None else "—"
            out.append(row)
    return out


@router.post("/leave-requests")
def request_leave(body: LeaveRequestIn, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(
        svc.request_leave,
        body.employee_id,
        body.leave_type_id,
        body.start_date,
        body.end_date,
        body.reason,
    )


@router.post("/leave-requests/{request_id}/approve")
def approve_leave(
    request_id: int,
    svc: Annotated[HRService, Depends(get_hr_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    api_call(svc.approve_leave, request_id, user.id if user else None)
    return {"message": "Approved"}


@router.post("/leave-requests/{request_id}/reject")
def reject_leave(request_id: int, svc: Annotated[HRService, Depends(get_hr_service)]):
    api_call(svc.reject_leave, request_id)
    return {"message": "Rejected"}


@router.get("/payroll-runs")
def payroll_runs(svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(svc.get_payroll_runs)


@router.post("/payroll-runs")
def create_payroll(
    body: PayrollIn,
    svc: Annotated[HRService, Depends(get_hr_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
    generate_slips: bool = Query(False),
):
    user = auth.current_user
    run = api_call(svc.create_payroll, body.period, created_by=user.id if user else None)
    if generate_slips and run and getattr(run, "id", None):
        api_call(svc.generate_payslips, run.id)
        run = next((r for r in api_call(svc.get_payroll_runs) if r.id == run.id), run)
    return run


@router.get("/payroll-runs/{payroll_id}/payslips")
def payslips(payroll_id: int, svc: Annotated[HRService, Depends(get_hr_service)]):
    slips = api_call(svc.get_payslips, payroll_id)
    employees = {e.id: e for e in api_call(svc.get_employees, "active")}
    out = []
    for s in slips or []:
        emp = employees.get(getattr(s, "employee_id", 0))
        out.append({
            "id": s.id,
            "payroll_id": s.payroll_id,
            "employee_id": s.employee_id,
            "employee_name": getattr(emp, "full_name", None) or f"Employee #{s.employee_id}",
            "basic_salary": s.basic_salary,
            "allowances": getattr(s, "allowances", 0),
            "deductions": getattr(s, "deductions", 0),
            "net_pay": s.net_pay,
            "status": getattr(s, "status", "draft"),
        })
    return out


@router.post("/payroll-runs/{payroll_id}/payslips")
def generate_payslips(payroll_id: int, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(svc.generate_payslips, payroll_id)


@router.get("/job-postings")
def job_postings(
    svc: Annotated[HRService, Depends(get_hr_service)],
    status: str | None = Query(None),
):
    return api_call(svc.get_job_postings, status=status)


@router.post("/job-postings")
def add_job_posting(
    body: JobPostingIn,
    svc: Annotated[HRService, Depends(get_hr_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(
        svc.add_job_posting,
        body.title,
        description=body.description,
        requirements=body.requirements,
        department_id=body.department_id,
        created_by=user.id if user else None,
    )


@router.get("/job-postings/{job_id}/applicants")
def applicants(job_id: int, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(svc.get_applicants, job_id)


@router.post("/job-postings/{job_id}/applicants")
def add_applicant(job_id: int, body: ApplicantIn, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(svc.add_applicant, job_id, body.name, body.email, phone=body.phone, notes=body.notes)


@router.patch("/applicants/{applicant_id}/stage")
def update_applicant_stage(
    applicant_id: int,
    body: ApplicantStageIn,
    svc: Annotated[HRService, Depends(get_hr_service)],
):
    api_call(svc.update_applicant_stage, applicant_id, body.stage)
    return {"message": "Stage updated"}


@router.get("/appraisals")
def appraisals(
    svc: Annotated[HRService, Depends(get_hr_service)],
    employee_id: int | None = Query(None),
):
    from backend.app.core.serialize import to_jsonable

    rows = api_call(svc.get_appraisals, employee_id=employee_id) or []
    names = _emp_name_map(svc)
    out = []
    for a in rows:
        row = to_jsonable(a) if not isinstance(a, dict) else dict(a)
        if isinstance(row, dict):
            eid = row.get("employee_id")
            row["employee_name"] = names.get(int(eid), f"#{eid}") if eid is not None else "—"
            out.append(row)
    return out


@router.post("/appraisals")
def add_appraisal(
    body: AppraisalIn,
    svc: Annotated[HRService, Depends(get_hr_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(
        svc.add_appraisal,
        body.employee_id,
        body.period,
        body.score,
        feedback=body.feedback,
        reviewer_id=user.id if user else None,
    )


@router.get("/claims")
def claims(
    svc: Annotated[HRService, Depends(get_hr_service)],
    employee_id: int | None = Query(None),
    status: str | None = Query(None),
):
    from backend.app.core.serialize import to_jsonable

    rows = api_call(svc.get_claims, employee_id=employee_id, status=status) or []
    names = _emp_name_map(svc)
    out = []
    for c in rows:
        row = to_jsonable(c) if not isinstance(c, dict) else dict(c)
        if isinstance(row, dict):
            eid = row.get("employee_id")
            row["employee_name"] = names.get(int(eid), f"#{eid}") if eid is not None else "—"
            out.append(row)
    return out


@router.post("/claims")
def submit_claim(body: ClaimIn, svc: Annotated[HRService, Depends(get_hr_service)]):
    return api_call(
        svc.submit_claim,
        body.employee_id,
        body.title,
        body.amount,
        body.category,
        body.claim_date,
        receipt_note=body.receipt_note,
    )


@router.post("/claims/{claim_id}/approve")
def approve_claim(
    claim_id: int,
    svc: Annotated[HRService, Depends(get_hr_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    api_call(svc.approve_claim, claim_id, user.id if user else None)
    return {"message": "Approved"}


@router.post("/claims/{claim_id}/reject")
def reject_claim(claim_id: int, svc: Annotated[HRService, Depends(get_hr_service)]):
    api_call(svc.reject_claim, claim_id)
    return {"message": "Rejected"}
