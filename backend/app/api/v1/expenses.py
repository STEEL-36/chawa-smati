"""Expenses API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth
from backend.app.deps import get_expense_service
from services.services import AuthService, ExpenseService


router = APIRouter(prefix="/expenses", tags=["expenses"])


class ExpenseIn(BaseModel):
    title: str = Field(min_length=1)
    amount: float = Field(gt=0)
    category: str = "Other"
    business_line: str = "shared"


@router.get("")
def list_expenses(
    svc: Annotated[ExpenseService, Depends(get_expense_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    return api_call(svc.get_page, page=page, page_size=page_size)


@router.get("/categories")
def categories(svc: Annotated[ExpenseService, Depends(get_expense_service)]):
    # categories() is defined without self on ExpenseService — call unbound.
    return {"categories": api_call(type(svc).categories)}


@router.post("")
def add_expense(
    body: ExpenseIn,
    svc: Annotated[ExpenseService, Depends(get_expense_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    # Flet parity: enforce expense limits via created_by + user_role.
    user = auth.current_user
    profile = auth.current_profile
    currency = getattr(profile, "currency_symbol", None) or getattr(profile, "currency", "$") or "$"
    return api_call(
        svc.add_expense,
        body.title,
        body.amount,
        body.category,
        created_by=user.id if user else None,
        user_role=getattr(user, "role", None) or "",
        currency_symbol=str(currency),
        business_line=body.business_line or "shared",
    )


@router.delete("/{expense_id}")
def delete_expense(expense_id: int, svc: Annotated[ExpenseService, Depends(get_expense_service)]):
    api_call(svc.delete_expense, expense_id)
    return {"message": "Deleted"}


@router.get("/totals")
def totals(svc: Annotated[ExpenseService, Depends(get_expense_service)]):
    by_line = api_call(svc.totals_by_business_line)
    return {
        "total": api_call(svc.total),
        "month_to_date": api_call(svc.month_to_date_total),
        "by_category": api_call(svc.by_category),
        "by_business_line": by_line,
    }
