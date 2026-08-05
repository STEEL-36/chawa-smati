"""Sales API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth
from backend.app.deps import get_inventory_lookup, get_sales_service, get_user_lookup
from services.services import AuthService, InventoryService, SalesService, UserManagementService


router = APIRouter(prefix="/sales", tags=["sales"])


class SaleIn(BaseModel):
    product_id: int
    quantity: float = Field(gt=0)
    unit_price: float | None = None


class DiscountRequestIn(BaseModel):
    product_id: int
    quantity: float = Field(gt=0)
    requested_price: float = Field(gt=0)
    discount_percentage: float = 0


class DiscountActionIn(BaseModel):
    notes: str = ""


@router.get("")
def list_sales(
    svc: Annotated[SalesService, Depends(get_sales_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    return api_call(svc.get_page, page=page, page_size=page_size)


@router.post("")
def create_sale(
    body: SaleIn,
    svc: Annotated[SalesService, Depends(get_sales_service)],
    users: Annotated[UserManagementService, Depends(get_user_lookup)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    # Flet parity: pass user_service so discount_enabled / discount_percentage can auto-approve.
    user = auth.current_user
    return api_call(
        svc.create_sale,
        body.product_id,
        body.quantity,
        unit_price=body.unit_price,
        created_by=user.id if user else None,
        user_service=users,
    )


@router.get("/revenue")
def revenue(svc: Annotated[SalesService, Depends(get_sales_service)]):
    return {
        "revenue": api_call(svc.total_revenue),
        "profit": api_call(svc.total_profit),
    }


@router.get("/products")
def sales_product_catalog(
    inv: Annotated[InventoryService, Depends(get_inventory_lookup)],
    _: Annotated[SalesService, Depends(get_sales_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    q: str = "",
    product_type: str | None = Query(None, description="storable | service"),
):
    """Flet sales form reads inventory catalog without requiring inventory module."""
    ptype = (product_type or "").strip().lower() or None
    if ptype and ptype not in ("storable", "service"):
        raise HTTPException(status_code=400, detail="product_type must be 'storable' or 'service'.")
    if q.strip():
        return api_call(
            inv.search_products,
            q.strip(),
            exclude_materials=True,
            product_type=ptype,
        )
    return api_call(
        inv.get_page,
        page=page,
        page_size=page_size,
        exclude_materials=True,
        product_type=ptype,
    )


@router.get("/discount-requests")
def discount_requests(svc: Annotated[SalesService, Depends(get_sales_service)]):
    return api_call(svc.get_discount_requests)


@router.post("/discount-requests")
def create_discount_request(
    body: DiscountRequestIn,
    svc: Annotated[SalesService, Depends(get_sales_service)],
    inv: Annotated[InventoryService, Depends(get_inventory_lookup)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    product = api_call(inv.get_by_id, body.product_id, status=404)
    regular = float(getattr(product, "price", 0) or 0)
    pct = body.discount_percentage
    if pct <= 0 and regular > 0:
        pct = max(0.0, (1 - body.requested_price / regular) * 100)
    return api_call(
        svc.create_discount_request,
        body.product_id,
        body.quantity,
        body.requested_price,
        regular,
        pct,
        user.id if user else None,
    )


@router.post("/discount-requests/{request_id}/approve")
def approve_discount(
    request_id: int,
    body: DiscountActionIn,
    svc: Annotated[SalesService, Depends(get_sales_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(svc.approve_discount_request, request_id, user.id if user else None)


@router.post("/discount-requests/{request_id}/reject")
def reject_discount(
    request_id: int,
    body: DiscountActionIn,
    svc: Annotated[SalesService, Depends(get_sales_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(svc.reject_discount_request, request_id, user.id if user else None, notes=body.notes)
