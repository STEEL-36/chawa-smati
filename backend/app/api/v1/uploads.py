"""Authenticated upload session creation + complete for React clients."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.auth.dependencies import get_current_auth
from services.services import AuthService
from utils.upload_service import get_upload_service

router = APIRouter(prefix="/uploads", tags=["uploads"])


class UploadSessionIn(BaseModel):
    file_name: str = Field(min_length=1)
    size_bytes: int = Field(gt=0)
    category: str = "document"
    metadata: dict | None = None


class CompleteBody(BaseModel):
    token: str
    parts: list[dict[str, Any]] | None = None


@router.post("/sessions")
def create_session(
    body: UploadSessionIn,
    auth: Annotated[AuthService, Depends(get_current_auth)],
):
    if not auth.organization_id:
        raise HTTPException(status_code=400, detail="No workspace selected")
    user = auth.current_user
    try:
        return get_upload_service().create_session(
            organization_id=auth.organization_id,
            user_id=user.id if user else None,
            file_name=body.file_name,
            size_bytes=body.size_bytes,
            category=body.category,
            metadata=body.metadata,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/{session_id}/complete")
def complete_upload(session_id: int, body: CompleteBody):
    """Parity with legacy upload complete — kept on v1 so React does not depend on legacy router."""
    try:
        return get_upload_service().mark_uploaded(
            session_id, token=body.token, multipart_parts=body.parts
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
