"""Restaurant ops API — POS workflows."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth, require_module
from backend.app.deps import get_inventory_lookup, get_restaurant_service
from services.restaurant_service import RestaurantService
from services.services import AuthService, InventoryService

router = APIRouter(prefix="/restaurant", tags=["restaurant"])


class TableIn(BaseModel):
    name: str = Field(min_length=1)
    seats: int = 0
    zone: str = ""


class TableStatusIn(BaseModel):
    status: str


class OrderStatusIn(BaseModel):
    status: str


class TicketStatusIn(BaseModel):
    status: str


class SettlementIn(BaseModel):
    payment_method: str = "cash"


class ServedItemIn(BaseModel):
    name: str = Field(min_length=1)
    price: float = Field(ge=0)
    station: str = "assembly"
    image_url: str = ""
    inventory_product_id: int | None = None


class ServedItemUpdateIn(BaseModel):
    name: str | None = None
    price: float | None = Field(default=None, ge=0)
    station: str | None = None
    active: bool | None = None
    image_url: str | None = None
    inventory_product_id: int | None = None


class ManualTicketIn(BaseModel):
    product_name: str = Field(min_length=1)
    quantity: float = Field(gt=0)
    unit_price: float = Field(ge=0)
    station: str = "assembly"
    table_id: str | None = None
    note: str = ""


class TableLayoutIn(BaseModel):
    map_x: int | None = Field(default=None, ge=0, le=100)
    map_y: int | None = Field(default=None, ge=0, le=100)
    zone: str | None = None


class DayMenuIn(BaseModel):
    product_id: int


class CloseTableIn(BaseModel):
    payment_method: str = "cash"


class StaffOrderIn(BaseModel):
    table_id: str = Field(min_length=1)
    product_id: int
    quantity: float = Field(default=1, gt=0)
    note: str = ""
    channel: str = "dine-in"
    sla_minutes: int = Field(default=15, gt=0)


@router.get("")
def get_store(svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    svc.reconcile_invoice_sync()
    store = svc.load()
    store["day_menu_items"] = svc.get_day_menu_items(store)
    return store


@router.put("")
def save_store(
    payload: dict[str, Any],
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
):
    return svc.save(payload)


@router.get("/metrics")
def metrics(svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.get_metrics()


@router.get("/products")
def restaurant_product_catalog(
    _: Annotated[RestaurantService, Depends(get_restaurant_service)],
    inv: Annotated[InventoryService, Depends(get_inventory_lookup)],
    page: int = Query(1, ge=1),
    page_size: int = Query(200, ge=1, le=200),
    q: str = "",
):
    """Flet restaurant menu linking reads inventory without requiring inventory module."""
    if q.strip():
        return api_call(inv.search_products, q.strip())
    return api_call(inv.get_page, page=page, page_size=page_size)


@router.get("/kitchen/ready")
def ready_board(svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.get_ready_board()


@router.post("/tables")
def create_table(body: TableIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.create_table(body.name, seats=body.seats, zone=body.zone)


@router.patch("/tables/{table_id}/status")
def table_status(table_id: str, body: TableStatusIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.set_table_status(table_id, body.status)


@router.get("/tables/{table_id}/links")
def table_links(table_id: str, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.get_table_links(table_id)


@router.post("/orders/staff")
def place_staff_order(body: StaffOrderIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    """Flet place_client_qr_order — staff places a table order from Restaurant Ops."""
    try:
        return svc.place_staff_order(
            table_id=body.table_id,
            product_id=body.product_id,
            quantity=body.quantity,
            note=body.note,
            channel=body.channel,
            sla_minutes=body.sla_minutes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/orders/{order_id}/accept")
def accept_order(
    order_id: str,
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return svc.accept_order(order_id, user.id if user else None)


@router.patch("/orders/{order_id}/status")
def order_status(order_id: str, body: OrderStatusIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.update_order_status(order_id, body.status)


@router.patch("/tickets/{ticket_id}/status")
def ticket_status(ticket_id: str, body: TicketStatusIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.update_ticket_status(ticket_id, body.status)


@router.post("/tables/{table_id}/settlement-tickets")
def create_settlement(table_id: str, body: SettlementIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.create_settlement_ticket(table_id, body.payment_method)


@router.post("/settlement-tickets/{ticket_id}/approve")
def approve_settlement(
    ticket_id: str,
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(svc.approve_settlement, ticket_id, user.id if user else None)


@router.post("/tickets/{ticket_id}/post-sale")
def post_ticket_sale(
    ticket_id: str,
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    """Flet kitchen 'Post Sale'."""
    user = auth.current_user
    return api_call(svc.post_ticket_sale, ticket_id, user.id if user else None)


@router.post("/orders/{order_id}/complete-and-post-sale")
def complete_order_and_post_sale(
    order_id: str,
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    """Flet QR 'Collect Payment & Post Sale'."""
    user = auth.current_user
    return api_call(svc.complete_order_and_post_sale, order_id, user.id if user else None)


@router.post("/served-items")
def add_served_item(body: ServedItemIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.add_served_item(
        body.name,
        body.price,
        station=body.station,
        image_url=body.image_url,
        inventory_product_id=body.inventory_product_id,
    )


@router.patch("/served-items/{item_id}")
def update_served_item(
    item_id: int,
    body: ServedItemUpdateIn,
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
):
    return svc.update_served_item(
        item_id,
        name=body.name,
        price=body.price,
        station=body.station,
        active=body.active,
        image_url=body.image_url,
        inventory_product_id=body.inventory_product_id,
    )


@router.delete("/served-items/{item_id}")
def delete_served_item(item_id: int, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    svc.delete_served_item(item_id)
    return {"message": "Deleted"}


@router.delete("/day-menu")
def clear_day_menu(svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.clear_day_menu()


@router.post("/tickets")
def create_ticket(body: ManualTicketIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.create_manual_ticket(
        body.product_name,
        body.quantity,
        body.unit_price,
        station=body.station,
        table_id=body.table_id,
        note=body.note,
    )


@router.patch("/tables/{table_id}/layout")
def update_table_layout(
    table_id: str,
    body: TableLayoutIn,
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
):
    return svc.update_table_layout(table_id, map_x=body.map_x, map_y=body.map_y, zone=body.zone)


@router.get("/tables/{table_id}/close-preview")
def close_preview(table_id: str, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.get_table_close_preview(table_id)


@router.post("/tables/{table_id}/sync-invoice")
def sync_invoice(table_id: str, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.sync_table_invoice(table_id)


@router.post("/tables/{table_id}/close")
def close_table(
    table_id: str,
    body: CloseTableIn,
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
):
    return svc.close_table(table_id, body.payment_method)


@router.post("/tables/{table_id}/clear-tickets")
def clear_table_tickets(
    table_id: str,
    svc: Annotated[RestaurantService, Depends(get_restaurant_service)],
):
    return svc.clear_table_tickets(table_id)


@router.get("/shift-report")
def shift_report(svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.get_shift_report()


@router.post("/day-menu/items")
def add_day_menu(body: DayMenuIn, svc: Annotated[RestaurantService, Depends(get_restaurant_service)]):
    return svc.add_to_day_menu(body.product_id)
