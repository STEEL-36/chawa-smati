"""Service management API — job cards behind services.job_cards flag."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.auth.dependencies import require_module
from backend.app.deps import get_services_job_card_service
from services.service_job_cards import ServicesFeatureDisabled, ServicesJobCardService
from services.services import AuthService

router = APIRouter(prefix="/services", tags=["services"])


class JobCardLineIn(BaseModel):
    product_id: int | None = None
    product_name: str = ""
    quantity: float = Field(default=1.0, gt=0)
    unit_price: float = Field(default=0.0, ge=0)
    line_type: str = "labour"


class JobCardIn(BaseModel):
    title: str = Field(min_length=1)
    customer_name: str = ""
    customer_id: int | None = None
    scheduled_at: datetime | None = None
    assigned_user_id: int | None = None
    notes: str = ""
    status: str = "draft"
    workflow_stage: str | None = None
    lines: list[JobCardLineIn] = Field(default_factory=list)


class JobCardUpdateIn(BaseModel):
    title: str | None = None
    customer_name: str | None = None
    customer_id: int | None = None
    scheduled_at: datetime | None = None
    clear_scheduled_at: bool = False
    assigned_user_id: int | None = None
    notes: str | None = None
    status: str | None = None
    workflow_stage: str | None = None
    checklist: dict[str, bool] | None = None
    lines: list[JobCardLineIn] | None = None


def _handle(exc: Exception) -> None:
    if isinstance(exc, ServicesFeatureDisabled):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


@router.get("/workflow-board")
def workflow_board(
    svc: Annotated[ServicesJobCardService, Depends(get_services_job_card_service)],
):
    """Industry process stage board (empty/disabled for retail)."""
    try:
        return svc.workflow_board()
    except Exception as e:
        _handle(e)


@router.get("/job-cards")
def list_job_cards(
    svc: Annotated[ServicesJobCardService, Depends(get_services_job_card_service)],
    status: str | None = None,
):
    try:
        return svc.list_job_cards(status=status)
    except Exception as e:
        _handle(e)


@router.get("/job-cards/{job_card_id}")
def get_job_card(
    job_card_id: int,
    svc: Annotated[ServicesJobCardService, Depends(get_services_job_card_service)],
):
    try:
        return svc.get_job_card(job_card_id)
    except Exception as e:
        _handle(e)


@router.post("/job-cards")
def create_job_card(
    body: JobCardIn,
    svc: Annotated[ServicesJobCardService, Depends(get_services_job_card_service)],
):
    try:
        return svc.create_job_card(
            title=body.title,
            customer_name=body.customer_name,
            customer_id=body.customer_id,
            scheduled_at=body.scheduled_at,
            assigned_user_id=body.assigned_user_id,
            notes=body.notes,
            status=body.status,
            lines=[ln.model_dump() for ln in body.lines],
            workflow_stage=body.workflow_stage,
        )
    except Exception as e:
        _handle(e)


@router.put("/job-cards/{job_card_id}")
def update_job_card(
    job_card_id: int,
    body: JobCardUpdateIn,
    svc: Annotated[ServicesJobCardService, Depends(get_services_job_card_service)],
):
    try:
        payload: dict[str, Any] = body.model_dump(exclude_unset=True)
        lines = payload.pop("lines", None)
        clear_scheduled_at = bool(payload.pop("clear_scheduled_at", False))
        return svc.update_job_card(
            job_card_id,
            title=payload.get("title"),
            customer_name=payload.get("customer_name"),
            customer_id=payload.get("customer_id"),
            scheduled_at=payload.get("scheduled_at"),
            assigned_user_id=payload.get("assigned_user_id"),
            notes=payload.get("notes"),
            status=payload.get("status"),
            lines=lines,
            clear_scheduled_at=clear_scheduled_at,
            workflow_stage=payload.get("workflow_stage"),
            checklist=payload.get("checklist"),
        )
    except Exception as e:
        _handle(e)


@router.delete("/job-cards/{job_card_id}")
def delete_job_card(
    job_card_id: int,
    svc: Annotated[ServicesJobCardService, Depends(get_services_job_card_service)],
):
    try:
        svc.delete_job_card(job_card_id)
        return {"ok": True}
    except Exception as e:
        _handle(e)


@router.get("/flags")
def services_flags_for_module(
    auth: Annotated[AuthService, Depends(require_module("services"))],
):
    """Convenience read for Services nav; same data as /settings/services."""
    from utils.org_settings import get_services_flags

    oid = getattr(auth, "_organization_id", None) or 0
    return get_services_flags(int(oid))
