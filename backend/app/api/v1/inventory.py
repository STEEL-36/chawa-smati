"""Inventory API."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.deps import get_inventory_service, get_transfer_token_service
from services.services import InventoryService
from services.transfer_token_service import TransferTokenService

router = APIRouter(prefix="/inventory", tags=["inventory"])


class ProductIn(BaseModel):
    name: str = Field(min_length=1)
    price: float = Field(ge=0)
    cost_price: float = Field(ge=0, default=0)
    stock: float = Field(ge=0, default=0)
    min_stock: float = Field(ge=0, default=0)
    # Optional so clients that omit it keep backward-compatible create (storable)
    # and updates that omit it do not overwrite an existing product_type.
    product_type: str | None = None
    # sales | materials — omitted → sales (retail-identical).
    stock_bucket: str | None = None


class ServiceDefinitionIn(BaseModel):
    """Optional materials BOM + labour estimates for service catalog items."""
    required_materials: list[dict] | None = None
    optional_materials: list[dict] | None = None
    estimated_labour_hours: float | None = None
    estimated_duration_minutes: float | None = None
    suggested_technician_ids: list[int] | None = None
    tax_profile: str | None = None


class TransferIn(BaseModel):
    to_organization_id: int
    lines: list[dict[str, Any]]
    note: str = ""


class StockRequestIn(BaseModel):
    lines: list[dict[str, Any]]
    notes: str = ""
    branch: str = ""
    transfer_mode: str = "stock_transfer"


class TokenValidateIn(BaseModel):
    token: str


class DispatchIn(BaseModel):
    lines: list[dict[str, Any]]
    transfer_mode: str | None = None


class ReceiveIn(BaseModel):
    lines: list[dict[str, Any]] | None = None
    action: str = "accept"


@router.get("/products")
def list_products(
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    q: str = "",
    stock_bucket: str | None = Query(default=None),
    product_type: str | None = Query(default=None),
):
    bucket = (stock_bucket or "").strip().lower() or None
    if bucket and bucket not in ("sales", "materials"):
        raise HTTPException(status_code=400, detail="stock_bucket must be 'sales' or 'materials'.")
    ptype = (product_type or "").strip().lower() or None
    if ptype and ptype not in ("storable", "service"):
        raise HTTPException(status_code=400, detail="product_type must be 'storable' or 'service'.")
    if q.strip():
        return api_call(
            svc.search_products,
            q.strip(),
            page=page,
            page_size=page_size,
            stock_bucket=bucket,
            product_type=ptype,
        )
    return api_call(
        svc.get_page,
        page=page,
        page_size=page_size,
        stock_bucket=bucket,
        product_type=ptype,
    )


@router.post("/products")
def add_product(body: ProductIn, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(
        svc.add_product,
        body.name,
        body.price,
        body.cost_price,
        body.stock,
        body.min_stock,
        body.product_type or "storable",
        body.stock_bucket or "sales",
    )


@router.put("/products/{product_id}")
def update_product(
    product_id: int,
    body: ProductIn,
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
):
    return api_call(
        svc.update_product,
        product_id,
        name=body.name,
        price=body.price,
        cost_price=body.cost_price,
        stock=body.stock,
        min_stock=body.min_stock,
        product_type=body.product_type,
        stock_bucket=body.stock_bucket,
    )


@router.get("/products/{product_id}/service-definition")
def get_service_definition(
    product_id: int,
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
):
    return api_call(svc.get_service_definition, product_id)


@router.put("/products/{product_id}/service-definition")
def put_service_definition(
    product_id: int,
    body: ServiceDefinitionIn,
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
):
    return api_call(svc.set_service_definition, product_id, body.model_dump())


@router.patch("/products/{product_id}/stock")
def update_stock(
    product_id: int,
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
    stock: float = Query(..., ge=0),
):
    return api_call(svc.set_stock, product_id, stock)


class ProductPricingIn(BaseModel):
    price: float = Field(ge=0)
    cost_price: float | None = Field(default=None, ge=0)


@router.patch("/products/{product_id}/pricing")
def update_pricing(
    product_id: int,
    body: ProductPricingIn,
    svc: Annotated[InventoryService, Depends(get_inventory_service)],
):
    """Update sell / cost price without rewriting the full product."""
    kwargs: dict[str, Any] = {"price": body.price}
    if body.cost_price is not None:
        kwargs["cost_price"] = body.cost_price
    return api_call(svc.update_product, product_id, **kwargs)


@router.delete("/products/{product_id}")
def delete_product(product_id: int, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    api_call(svc.delete_product, product_id)
    return {"message": "Deleted"}


# ── Transfer token system ─────────────────────────────────────────────────────

@router.get("/transfers/capabilities")
def transfer_capabilities(svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)]):
    return svc.capabilities()


@router.get("/transfers/destinations")
def transfer_destinations():
    """Removed — businesses must not browse other tenants."""
    return []


@router.post("/transfers/requests")
def create_stock_request(
    body: StockRequestIn,
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
):
    return api_call(
        svc.create_stock_request,
        lines=body.lines,
        notes=body.notes,
        branch=body.branch,
        transfer_mode=body.transfer_mode,
    )


@router.post("/transfers/requests/{request_id}/token")
def generate_transfer_token(
    request_id: int,
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
):
    return api_call(svc.generate_token, request_id)


@router.post("/transfers/token/validate")
def validate_transfer_token(
    body: TokenValidateIn,
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
):
    return api_call(svc.validate_token, body.token)


@router.post("/transfers/token/validate-receive")
def validate_receive_token(
    body: TokenValidateIn,
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
):
    return api_call(svc.validate_receive_token, body.token)


@router.post("/transfers/requests/{request_id}/dispatch")
def dispatch_transfer(
    request_id: int,
    body: DispatchIn,
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
):
    return api_call(
        svc.dispatch_transfer,
        request_id,
        lines=body.lines,
        transfer_mode=body.transfer_mode,
    )


@router.post("/transfers/requests/{request_id}/receive")
def receive_transfer(
    request_id: int,
    body: ReceiveIn,
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
):
    return api_call(
        svc.receive_transfer,
        request_id,
        lines=body.lines,
        action=body.action,
    )


@router.post("/transfers/requests/{request_id}/cancel")
def cancel_token_request(
    request_id: int,
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
):
    return api_call(svc.cancel_request, request_id)


@router.get("/transfers/reports")
def transfer_reports(
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
    report_type: str = Query("all"),
    limit: int = Query(100, ge=1, le=500),
):
    return api_call(svc.list_reports, report_type, limit)


@router.get("/transfers/requests/{request_id}/audit")
def transfer_audit(
    request_id: int,
    svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
):
    return api_call(svc.get_audit_trail, request_id)


@router.get("/transfers/history")
def transfer_history(
    inv: Annotated[InventoryService, Depends(get_inventory_service)],
    token_svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)],
    limit: int = Query(40, ge=1, le=200),
):
    legacy = (
        api_call(inv.list_inventory_transfer_history, limit)
        if inv.can_view_cross_workspace_transfer_history()
        else []
    )
    modern = (
        api_call(token_svc.list_reports, "completed", limit)
        if token_svc.can_view_transfer_reports()
        else []
    )
    return {"legacy": legacy, "token_transfers": modern}


@router.get("/transfers/incoming")
def incoming_transfers(svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)]):
    return api_call(svc.list_incoming)


@router.get("/transfers/outgoing")
def outgoing_transfers(svc: Annotated[TransferTokenService, Depends(get_transfer_token_service)]):
    return api_call(svc.list_outgoing)


# Legacy workspace-picker transfer (disabled)
@router.post("/transfers")
def request_transfer(body: TransferIn, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    raise HTTPException(
        status_code=400,
        detail="Direct workspace transfers are disabled. Use a transfer token from the receiving business.",
    )


@router.post("/transfers/{transfer_id}/approve")
def approve_transfer(transfer_id: int, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.approve_inventory_transfer, transfer_id)


@router.post("/transfers/{transfer_id}/reject")
def reject_transfer(transfer_id: int, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.reject_inventory_transfer, transfer_id)


@router.post("/transfers/{transfer_id}/cancel")
def cancel_transfer(transfer_id: int, svc: Annotated[InventoryService, Depends(get_inventory_service)]):
    return api_call(svc.cancel_inventory_transfer_request, transfer_id)
