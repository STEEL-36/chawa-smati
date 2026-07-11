"""Manager ops API — approvals queue + local ops JSON."""

from __future__ import annotations

import json
import os
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth, require_module
from backend.app.deps import get_hr_lookup, get_inventory_lookup, get_sales_lookup
from services.services import AuthService, HRService, InventoryService, SalesService

router = APIRouter(prefix="/manager", tags=["manager"])


def _ops_path(org_id: int) -> str:
    os.makedirs("uploads", exist_ok=True)
    return os.path.join("uploads", f"manager_ops_org_{org_id}.json")


@router.get("/approvals")
def approvals(
    sales: Annotated[SalesService, Depends(get_sales_lookup)],
    inventory: Annotated[InventoryService, Depends(get_inventory_lookup)],
    hr: Annotated[HRService, Depends(get_hr_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    discounts = api_call(sales.get_discount_requests) or []
    transfers = api_call(inventory.list_pending_incoming_inventory_transfers) or []
    claims = api_call(hr.get_claims) or []
    leave = api_call(hr.get_leave_requests) or []
    pending_claims = [c for c in claims if c.get("status") == "draft"]
    pending_leave = [r for r in leave if r.get("status") == "pending"]
    return {
        "discount_requests": discounts,
        "incoming_transfers": transfers,
        "claims": claims,
        "leave_requests": leave,
        "stats": {
            "pending_discounts": len(discounts),
            "pending_transfers": len(transfers),
            "pending_claims": len(pending_claims),
            "pending_leave": len(pending_leave),
            "total_pending": len(discounts) + len(transfers) + len(pending_claims) + len(pending_leave),
        },
    }


@router.post("/discount-requests/{request_id}/approve")
def approve_discount(
    request_id: int,
    sales: Annotated[SalesService, Depends(get_sales_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    user = auth.current_user
    return api_call(sales.approve_discount_request, request_id, user.id if user else None)


@router.post("/discount-requests/{request_id}/reject")
def reject_discount(
    request_id: int,
    sales: Annotated[SalesService, Depends(get_sales_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    user = auth.current_user
    return api_call(sales.reject_discount_request, request_id, user.id if user else None)


@router.post("/transfers/{transfer_id}/approve")
def approve_transfer(
    transfer_id: int,
    inventory: Annotated[InventoryService, Depends(get_inventory_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    return api_call(inventory.approve_inventory_transfer, transfer_id)


@router.post("/transfers/{transfer_id}/reject")
def reject_transfer(
    transfer_id: int,
    inventory: Annotated[InventoryService, Depends(get_inventory_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    return api_call(inventory.reject_inventory_transfer, transfer_id)


@router.post("/claims/{claim_id}/approve")
def approve_claim(
    claim_id: int,
    hr: Annotated[HRService, Depends(get_hr_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    user = auth.current_user
    api_call(hr.approve_claim, claim_id, user.id if user else None)
    return {"message": "Approved"}


@router.post("/claims/{claim_id}/reject")
def reject_claim(
    claim_id: int,
    hr: Annotated[HRService, Depends(get_hr_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    api_call(hr.reject_claim, claim_id)
    return {"message": "Rejected"}


@router.post("/leave-requests/{request_id}/approve")
def approve_leave(
    request_id: int,
    hr: Annotated[HRService, Depends(get_hr_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    user = auth.current_user
    return api_call(hr.approve_leave, request_id, user.id if user else None)


@router.post("/leave-requests/{request_id}/reject")
def reject_leave(
    request_id: int,
    hr: Annotated[HRService, Depends(get_hr_lookup)],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    return api_call(hr.reject_leave, request_id)


@router.get("/ops")
def get_ops(auth: Annotated[AuthService, Depends(require_module("manager"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    path = _ops_path(oid)
    if not os.path.isfile(path):
        return {"checklist": {}, "handover_log": [], "decision_log": [], "assignments": {}}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@router.put("/ops")
def save_ops(
    payload: dict[str, Any],
    auth: Annotated[AuthService, Depends(require_module("manager"))],
):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with open(_ops_path(oid), "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return payload
