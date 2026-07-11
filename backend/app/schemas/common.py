"""Shared Pydantic schemas."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class MessageOut(BaseModel):
    message: str


class ErrorOut(BaseModel):
    detail: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    role_label: str | None = None
    is_active: bool = True


class OrganizationOut(BaseModel):
    id: int
    name: str
    role: str


class WorkspaceProfileOut(BaseModel):
    business_name: str
    business_type: str
    currency: str
    timezone: str = "UTC"
    vat_percent: float = 16.0
    default_invoice_due_days: int = 30


class PaginatedOut(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class PaginationParams(BaseModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(25, ge=1, le=200)


def user_to_out(user) -> UserOut:
    return UserOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        role_label=getattr(user, "role_label", None),
        is_active=getattr(user, "is_active", True),
    )


def page_to_out(page_obj, mapper) -> dict[str, Any]:
    return {
        "items": [mapper(i) for i in page_obj.items],
        "total": page_obj.total,
        "page": page_obj.page,
        "page_size": page_obj.page_size,
        "pages": page_obj.pages,
    }
