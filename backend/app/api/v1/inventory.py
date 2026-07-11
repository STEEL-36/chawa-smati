"""Inventory API."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.deps import get_inventory_service
from services.services import InventoryService

router = APIRouter(prefix="/inventory", tags=["inventory"])


class ProductIn(BaseModel):
    name: str = Field(min_length=1)
    price: float = Field(ge=0)
    cost_price: float = Field(ge=0, default=0)
    stock: float = Field(ge=0, default=0)
    min_stock: float = Field(ge=0, default=0)


class TransferIn(BaseModel):
    to_organization_id: int
    lines: list[dict[str, Any]]
    note: str = ""


@router.get("/products")
def list_products(
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    q: str = "",
):
    if q.strip():
        return api_call(svc.search_products, q.strip())
    return api_call(svc.get_page, page=page, page_size=page_size)


@router.post("/products")
def add_product(body: ProductIn, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(
        svc.add_product, body.name, body.price, body.cost_price, body.stock, body.min_stock
    )


@router.put("/products/{product_id}")
def update_product(
    product_id: int,
    body: ProductIn,
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
):
    # Keyword args required — positional 5th param is stock, not min_stock (Flet parity).
    return api_call(
        svc.update_product,
        product_id,
        name=body.name,
        price=body.price,
        cost_price=body.cost_price,
        stock=body.stock,
        min_stock=body.min_stock,
    )


@router.patch("/products/{product_id}/stock")
def update_stock(
    product_id: int,
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
    stock: float = Query(..., ge=0),
):
    """Set absolute on-hand quantity (API contract: `stock` = target level, not delta)."""
    return api_call(svc.set_stock, product_id, stock)


@router.delete("/products/{product_id}")
def delete_product(product_id: int, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    api_call(svc.delete_product, product_id)
    return {"message": "Deleted"}


def _parse_transfer_lines(lines: list[dict[str, Any]]) -> list[tuple[int, int]]:
    parsed: list[tuple[int, int]] = []
    for line in lines:
        pid = line.get("product_id", line.get("from_product_id"))
        qty = line.get("quantity", line.get("qty"))
        if pid is None or qty is None:
            raise HTTPException(status_code=400, detail="Each line needs product_id and quantity")
        parsed.append((int(pid), int(qty)))
    return parsed


@router.get("/transfers/capabilities")
def transfer_capabilities(svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return {
        "can_request": svc.can_request_inter_workspace_inventory_transfer(),
        "can_approve": svc.can_approve_inter_workspace_inventory_transfers(),
        "can_view_history": svc.can_view_cross_workspace_transfer_history(),
    }


@router.get("/transfers/destinations")
def transfer_destinations(svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.list_transfer_destination_workspaces)


@router.get("/transfers/history")
def transfer_history(
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
    limit: int = Query(40, ge=1, le=200),
):
    return api_call(svc.list_inventory_transfer_history, limit)


@router.post("/transfers")
def request_transfer(body: TransferIn, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    lines = _parse_transfer_lines(body.lines)
    return api_call(
        svc.request_inventory_transfer_to_workspace,
        body.to_organization_id,
        lines,
        note=body.note,
    )


@router.get("/transfers/incoming")
def incoming_transfers(svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.list_pending_incoming_inventory_transfers)


@router.get("/transfers/outgoing")
def outgoing_transfers(svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.list_pending_outgoing_inventory_transfers)


@router.post("/transfers/{transfer_id}/approve")
def approve_transfer(transfer_id: int, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.approve_inventory_transfer, transfer_id)


@router.post("/transfers/{transfer_id}/reject")
def reject_transfer(transfer_id: int, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.reject_inventory_transfer, transfer_id)


@router.post("/transfers/{transfer_id}/cancel")
def cancel_transfer(transfer_id: int, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.cancel_inventory_transfer_request, transfer_id)
