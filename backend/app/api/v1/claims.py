"""Claims API (employee self-service)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import require_module
from backend.app.deps import get_hr_lookup
from services.services import AuthService, HRService

router = APIRouter(prefix="/claims", tags=["claims"])


class ClaimIn(BaseModel):
    title: str = Field(min_length=1)
    amount: float = Field(gt=0)
    category: str = "Other"
    date: str
    receipt_note: str = ""


def _resolve_employee(hr: HRService, auth: AuthService):
    user = auth.current_user
    if not user:
        raise ValueError("Not logged in.")
    emp = hr.get_employee_by_user(user_id=user.id, email=user.email)
    if emp:
        return emp
    if user.role == "admin":
        parts = (user.full_name or "Admin User").split()
        fn = parts[0]
        ln = " ".join(parts[1:]) if len(parts) > 1 else "User"
        try:
            hr.add_employee(
                fn, ln, user.email, job_title="Administrator",
                hire_date=date.today(), salary=0.0, user_id=user.id,
            )
        except ValueError:
            pass
        emp = hr.get_employee_by_user(user_id=user.id, email=user.email)
    if not emp:
        raise ValueError("Employee profile required. Contact HR to link your account.")
    return emp


@router.get("/mine")
def my_claims(
    svc: Annotated[HRService, Depends(get_hr_lookup)],
    auth: Annotated[AuthService, Depends(require_module("claims"))],
):
    emp = _resolve_employee(svc, auth)
    return api_call(svc.get_claims, employee_id=emp.id)


@router.post("")
def submit_claim(
    body: ClaimIn,
    svc: Annotated[HRService, Depends(get_hr_lookup)],
    auth: Annotated[AuthService, Depends(require_module("claims"))],
):
    emp = _resolve_employee(svc, auth)
    claim_date = date.fromisoformat(body.date)
    return api_call(
        svc.submit_claim,
        emp.id,
        body.title,
        body.amount,
        body.category,
        claim_date,
        receipt_note=body.receipt_note,
    )
