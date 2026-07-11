"""Documents API — wraps StaffDocumentService / LetterTemplateService."""

from __future__ import annotations

from typing import Annotated, Optional

import os
import tempfile

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.app.api.helpers import api_call
from backend.app.auth.dependencies import get_current_auth, require_module
from backend.app.deps import get_claim_routing_service, get_documents_service, get_templates_service
from services.services import AuthService, ClaimRoutingService, LetterTemplateService, StaffDocumentService

router = APIRouter(prefix="/documents", tags=["documents"])


class StaffDocFromSessionIn(BaseModel):
    session_id: int
    token: str
    title: str = Field(min_length=1)
    doc_type: str = "Letter"
    notes: str = ""
    recipient_role: str = "manager"


class TemplateFromSessionIn(BaseModel):
    session_id: int
    token: str
    title: str = Field(min_length=1)
    department: str = "General"
    template_type: str = "Offer Letter"
    notes: str = ""


@router.get("/staff")
def staff_documents(
    svc: Annotated[StaffDocumentService, Depends(get_documents_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
    mine: bool = Query(False, description="Only documents uploaded by current user"),
    recipient_role: Optional[str] = Query(None),
):
    uploaded_by = None
    if mine:
        user = auth.current_user
        uploaded_by = user.id if user else None
    return api_call(svc.get_all, uploaded_by=uploaded_by, recipient_role=recipient_role)


@router.get("/inbox")
def inbox_documents(
    svc: Annotated[StaffDocumentService, Depends(get_documents_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    role = user.role if user else None
    return api_call(svc.get_all, recipient_role=role)


@router.post("/staff/from-session")
def register_staff_document(
    body: StaffDocFromSessionIn,
    svc: Annotated[StaffDocumentService, Depends(get_documents_service)],
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    user = auth.current_user
    return api_call(
        svc.upload_from_session,
        body.session_id,
        token=body.token,
        title=body.title,
        doc_type=body.doc_type,
        notes=body.notes,
        uploaded_by=user.id if user else None,
        recipient_role=body.recipient_role,
    )


@router.post("/staff/{doc_id}/acknowledge")
def acknowledge_document(
    doc_id: int,
    svc: Annotated[StaffDocumentService, Depends(get_documents_service)],
):
    return api_call(svc.acknowledge, doc_id)


@router.post("/staff/{doc_id}/archive")
def archive_document(
    doc_id: int,
    svc: Annotated[StaffDocumentService, Depends(get_documents_service)],
):
    return api_call(svc.archive, doc_id)


@router.get("/staff/{doc_id}/download")
def download_staff_document(
    doc_id: int,
    svc: Annotated[StaffDocumentService, Depends(get_documents_service)],
):
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".bin")
    tmp.close()
    try:
        path = api_call(svc.download, doc_id, tmp.name)
        return FileResponse(path, filename=os.path.basename(path), media_type="application/octet-stream")
    except Exception as exc:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/staff/{doc_id}")
def delete_staff_document(
    doc_id: int,
    svc: Annotated[StaffDocumentService, Depends(get_documents_service)],
):
    return api_call(svc.delete, doc_id)


@router.get("/templates")
def letter_templates(svc: Annotated[LetterTemplateService, Depends(get_templates_service)]):
    return api_call(svc.get_all)


@router.post("/templates/from-session")
def register_letter_template(
    body: TemplateFromSessionIn,
    svc: Annotated[LetterTemplateService, Depends(get_templates_service)],
    auth: Annotated[AuthService, Depends(require_module("hr"))],
):
    user = auth.current_user
    role = (user.role if user else "") or ""
    if role not in ("hr", "admin"):
        raise HTTPException(status_code=403, detail="Only HR or admin can upload templates.")
    return api_call(
        svc.upload_from_session,
        body.session_id,
        token=body.token,
        title=body.title,
        department=body.department,
        template_type=body.template_type,
        notes=body.notes,
        uploaded_by=user.id if user else None,
    )


@router.delete("/templates/{template_id}")
def delete_letter_template(
    template_id: int,
    svc: Annotated[LetterTemplateService, Depends(get_templates_service)],
    auth: Annotated[AuthService, Depends(require_module("hr"))],
):
    user = auth.current_user
    role = (user.role if user else "") or ""
    if role not in ("hr", "admin"):
        raise HTTPException(status_code=403, detail="Only HR or admin can delete templates.")
    return api_call(svc.delete, template_id)


@router.get("/templates/{template_id}/download")
def download_letter_template(
    template_id: int,
    svc: Annotated[LetterTemplateService, Depends(get_templates_service)],
):
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".bin")
    tmp.close()
    try:
        path = api_call(svc.download, template_id, tmp.name)
        return FileResponse(path, filename=os.path.basename(path), media_type="application/octet-stream")
    except Exception as exc:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/claim-routing")
def claim_routing(
    _: Annotated[AuthService, Depends(require_module("documents"))],
    svc: Annotated[ClaimRoutingService, Depends(get_claim_routing_service)],
):
    """Documents UI may read routing; Settings owns writes (Flet parity)."""
    return api_call(svc.get_all)
