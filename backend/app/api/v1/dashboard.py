"""Dashboard / finance summary API."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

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


@router.get("/financial-report")
def financial_report(
    svc: Annotated[FinanceService, Depends(get_finance_service)],
    interval: str = Query("day", description="day | week | month | year | custom"),
    start: date | None = Query(None, description="Start date (required for custom)"),
    end: date | None = Query(None, description="End date (required for custom)"),
    business_line: str | None = Query(
        None, description="inventory | service | combined (hybrid filter)"
    ),
):
    return api_call(
        svc.financial_report,
        interval=interval,
        start=start,
        end=end,
        business_line=business_line,
    )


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
