"""Invoices API."""

from __future__ import annotations

import os
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth
from backend.app.deps import get_inventory_lookup, get_invoice_service
from services.services import AuthService, InventoryService, InvoiceService

router = APIRouter(prefix="/invoices", tags=["invoices"])


class InvoiceCreateIn(BaseModel):
    customer_name: str = ""
    customer_email: str = ""
    customer_phone: str = ""
    customer_address: str = ""
    due_date: str | None = None
    notes: str = ""
    vat_percent: float | None = None
    discount_percent: float = Field(default=0, ge=0, le=100)
    customer_id: int | None = None
    affects_business: bool = True


class InvoiceDraftSettingsIn(BaseModel):
    vat_percent: float | None = Field(default=None, ge=0)
    discount_percent: float | None = Field(default=None, ge=0, le=100)
    affects_business: bool | None = None


class InvoiceLineIn(BaseModel):
    product_id: int
    product_name: str = ""
    quantity: float = Field(gt=0)
    unit_price: float | None = None
    description: str = ""


@router.get("")
def list_invoices(
    svc: Annotated[InvoiceService, Depends(get_invoice_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    q: str = "",
    status: str = "",
):
    return api_call(svc.get_page, page=page, page_size=page_size, q=q, status=status)


@router.get("/products")
def invoice_product_catalog(
    inv: Annotated[InventoryService, Depends(get_inventory_lookup)],
    _: Annotated[InvoiceService, Depends(get_invoice_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    q: str = "",
):
    """Flet invoice form reads inventory catalog without requiring inventory module."""
    if q.strip():
        return api_call(inv.search_products, q.strip(), exclude_materials=True)
    return api_call(inv.get_page, page=page, page_size=page_size, exclude_materials=True)


@router.get("/{invoice_id}")
def get_invoice(invoice_id: int, svc: Annotated[InvoiceService, Depends(get_invoice_service)]):
    return api_call(svc.get_by_id, invoice_id, status=404)


@router.post("")
def create_invoice(body: InvoiceCreateIn, svc: Annotated[InvoiceService, Depends(get_invoice_service)]):
    kwargs: dict = {
        "customer_address": body.customer_address or "",
        "notes": body.notes,
        "due_date": body.due_date,
        "discount_percent": body.discount_percent,
        "customer_id": body.customer_id,
        "affects_business": body.affects_business,
    }
    if body.vat_percent is not None:
        kwargs["vat_percent"] = body.vat_percent
    return api_call(svc.create_invoice, body.customer_name, body.customer_email, **kwargs)


@router.patch("/{invoice_id}/draft-settings")
def update_draft_settings(
    invoice_id: int,
    body: InvoiceDraftSettingsIn,
    svc: Annotated[InvoiceService, Depends(get_invoice_service)],
):
    return api_call(
        svc.update_draft_settings,
        invoice_id,
        vat_percent=body.vat_percent,
        discount_percent=body.discount_percent,
        affects_business=body.affects_business,
    )


@router.post("/{invoice_id}/lines")
def add_line(
    invoice_id: int,
    body: InvoiceLineIn,
    svc: Annotated[InvoiceService, Depends(get_invoice_service)],
    inv: Annotated[InventoryService, Depends(get_inventory_lookup)],
):
    # Flet: blank rate → catalog product price (never force 0).
    unit_price = body.unit_price
    product_name = (body.product_name or body.description or "").strip() or "Line item"
    if unit_price is None or not (body.product_name or "").strip():
        product = api_call(inv.get_by_id, body.product_id, status=404)
        if unit_price is None:
            unit_price = float(getattr(product, "price", 0) or 0)
        if not (body.product_name or "").strip():
            product_name = str(getattr(product, "name", None) or product_name)
    return api_call(
        svc.add_line,
        invoice_id,
        body.product_id,
        product_name,
        body.quantity,
        float(unit_price if unit_price is not None else 0.0),
        body.description,
    )


@router.delete("/{invoice_id}/lines/{line_id}")
def remove_line(
    invoice_id: int,
    line_id: int,
    svc: Annotated[InvoiceService, Depends(get_invoice_service)],
):
    return api_call(svc.remove_line, invoice_id, line_id)


class InvoicePaymentIn(BaseModel):
    amount: float | None = None
    payment_method: str = "cash"
    reference: str = ""


@router.post("/{invoice_id}/confirm")
def confirm(invoice_id: int, svc: Annotated[InvoiceService, Depends(get_invoice_service)]):
    return api_call(svc.confirm, invoice_id)


@router.post("/{invoice_id}/paid")
def mark_paid(
    invoice_id: int,
    svc: Annotated[InvoiceService, Depends(get_invoice_service)],
    body: InvoicePaymentIn | None = None,
):
    amount = body.amount if body else None
    payment_method = body.payment_method if body else "cash"
    reference = body.reference if body else ""
    return api_call(svc.receive_payment, invoice_id, amount, payment_method, reference)


@router.post("/{invoice_id}/cancel")
def cancel(invoice_id: int, svc: Annotated[InvoiceService, Depends(get_invoice_service)]):
    return api_call(svc.cancel, invoice_id)


@router.delete("/{invoice_id}")
def delete_invoice(invoice_id: int, svc: Annotated[InvoiceService, Depends(get_invoice_service)]):
    api_call(svc.delete, invoice_id)
    return {"message": "Deleted"}


def _invoice_pdf_kwargs(auth: AuthService) -> dict:
    """Flet ``invoice_view._pdf_branding`` kwargs for InvoiceService.export_pdf*."""
    from utils.app_branding import APP_VERSION, org_branding_for_docs

    oid = auth.organization_id
    brand = org_branding_for_docs(oid)
    profile = auth.current_profile
    currency = getattr(profile, "currency", None) or "TZS"
    biz = (getattr(profile, "business_name", None) or "").strip() if profile else ""
    display_name = (
        (brand.get("legal_name") or "").strip()
        or (brand.get("brand_name") or "").strip()
        or biz
        or "TibaERP"
    )
    currency_code = ""
    cur = str(currency).strip()
    if cur and not cur.startswith("$"):
        currency_code = cur
    branding = {
        **brand,
        "legal_name": (brand.get("legal_name") or "").strip() or display_name,
        "currency_code": currency_code,
        "app_version": APP_VERSION,
    }
    return {
        "business_name": display_name,
        "currency_symbol": currency,
        "accent_color": brand.get("accent_color"),
        "subtitle": (brand.get("tagline") or "").strip() or "Workspace Operations",
        "footer_text": (brand.get("footer_text") or brand.get("contact") or "").strip(),
        "branding": branding,
    }


@router.post("/{invoice_id}/pdf")
def export_pdf(
    invoice_id: int,
    svc: Annotated[InvoiceService, Depends(get_invoice_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    kwargs = _invoice_pdf_kwargs(auth)
    result = api_call(svc.export_pdf_async, invoice_id, **kwargs)
    if isinstance(result, dict):
        return result
    return {"path": result}


@router.get("/{invoice_id}/pdf/download")
def download_pdf(
    invoice_id: int,
    svc: Annotated[InvoiceService, Depends(get_invoice_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    """Flet parity: generate if needed, then return the PDF file for browser download/print."""
    from fastapi import HTTPException
    from fastapi.responses import Response

    def _export_now() -> str | None:
        kwargs = _invoice_pdf_kwargs(auth)
        api_call(svc.export_pdf, invoice_id, **kwargs)
        return api_call(svc.get_stored_pdf_path, invoice_id)

    # Always regenerate so Admin → Company Logo / branding changes appear (Flet export parity).
    path = _export_now()
    if not path or not os.path.isfile(path) or os.path.getsize(path) < 8:
        raise HTTPException(status_code=404, detail="Invoice PDF not available.")

    # Read into memory so nginx/proxy cannot truncate FileResponse streams to 0 bytes.
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=500, detail="Generated invoice PDF is invalid.")

    filename = os.path.basename(path).replace("/", "-")
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(data)),
            "Cache-Control": "no-store",
        },
    )
