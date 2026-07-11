"""Users / staff management API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth
from backend.app.deps import get_expense_limit_service, get_sales_lookup, get_users_service
from services.services import AuthService, ExpenseLimitService, SalesService, UserManagementService

router = APIRouter(prefix="/users", tags=["users"])


class UserCreateIn(BaseModel):
    full_name: str
    email: str
    password: str = Field(min_length=8)
    role: str = "sales"


class RoleUpdateIn(BaseModel):
    role: str


class ExpenseLimitIn(BaseModel):
    role: str | None = None
    user_id: int | None = None
    category: str = "all"
    daily: float = 0
    monthly: float = 0
    yearly: float = 0


class PasswordResetIn(BaseModel):
    new_password: str = Field(min_length=8)


class DiscountSettingsIn(BaseModel):
    percentage: float = 0
    enabled: bool = False


class DiscountRejectIn(BaseModel):
    notes: str = ""


@router.get("")
def list_users(svc: Annotated[UserManagementService, Depends(get_users_service)]):
    return api_call(svc.get_all_users)


@router.post("")
def create_user(body: UserCreateIn, svc: Annotated[UserManagementService, Depends(get_users_service)]):
    return api_call(svc.create_user, body.full_name, body.email, body.password, body.role)


@router.patch("/{user_id}/role")
def update_role(
    user_id: int,
    body: RoleUpdateIn,
    svc: Annotated[UserManagementService, Depends(get_users_service)],
):
    return api_call(svc.update_role, user_id, body.role)


@router.post("/{user_id}/toggle-active")
def toggle_active(user_id: int, svc: Annotated[UserManagementService, Depends(get_users_service)]):
    return api_call(svc.toggle_active, user_id)


@router.get("/expense-limits")
def expense_limits(svc: Annotated[ExpenseLimitService, Depends(get_expense_limit_service)]):
    return api_call(svc.get_all)


@router.post("/expense-limits")
def set_limit(body: ExpenseLimitIn, svc: Annotated[ExpenseLimitService, Depends(get_expense_limit_service)]):
    return api_call(
        svc.set_limit,
        category=body.category,
        daily=body.daily,
        monthly=body.monthly,
        yearly=body.yearly,
        role=body.role,
        user_id=body.user_id,
    )


@router.get("/discount-requests")
def discount_requests(svc: Annotated[SalesService, Depends(get_sales_lookup)]):
    return api_call(svc.get_discount_requests)


@router.post("/discount-requests/{request_id}/approve")
def approve_discount(
    request_id: int,
    svc: Annotated[SalesService, Depends(get_sales_lookup)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(svc.approve_discount_request, request_id, user.id if user else None)


@router.post("/discount-requests/{request_id}/reject")
def reject_discount(
    request_id: int,
    body: DiscountRejectIn,
    svc: Annotated[SalesService, Depends(get_sales_lookup)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(svc.reject_discount_request, request_id, user.id if user else None, notes=body.notes)


@router.post("/{user_id}/reset-password")
def reset_password(
    user_id: int,
    body: PasswordResetIn,
    svc: Annotated[UserManagementService, Depends(get_users_service)],
):
    api_call(svc.reset_password, user_id, body.new_password)
    return {"message": "Password updated"}


@router.patch("/{user_id}/discount-settings")
def update_discount_settings(
    user_id: int,
    body: DiscountSettingsIn,
    svc: Annotated[UserManagementService, Depends(get_users_service)],
):
    return api_call(svc.update_discount_settings, user_id, body.percentage, body.enabled)


@router.delete("/expense-limits/{limit_id}")
def delete_limit(
    limit_id: int,
    svc: Annotated[ExpenseLimitService, Depends(get_expense_limit_service)],
):
    api_call(svc.delete_limit, limit_id)
    return {"message": "Limit removed"}
