"""Dashboard / finance summary API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.app.api.helpers import api_call
from backend.app.deps import get_finance_service, get_inventory_lookup
from services.services import FinanceService, InventoryService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(svc: Annotated[FinanceService, Depends(get_finance_service)]):
    return api_call(svc.summary)


@router.get("/activity")
def activity(svc: Annotated[FinanceService, Depends(get_finance_service)]):
    return api_call(svc.recent_activity)


@router.get("/series")
def series(svc: Annotated[FinanceService, Depends(get_finance_service)]):
    return api_call(svc.daily_series)


@router.get("/low-stock")
def low_stock(svc: Annotated[InventoryService, Depends(get_inventory_lookup)]):
    return api_call(svc.get_low_stock)


@router.get("/inventory-summary")
def inventory_summary(svc: Annotated[InventoryService, Depends(get_inventory_lookup)]):
    return api_call(svc.inventory_summary)


@router.get("/top-products")
def top_products(svc: Annotated[InventoryService, Depends(get_inventory_lookup)]):
    """Flet dashboard Top products — first page of catalog (5)."""
    return api_call(svc.get_page, page=1, page_size=5)
