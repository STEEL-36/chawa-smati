"""Organizations API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.app.auth.dependencies import get_current_auth
from services.services import AuthService

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("/mine")
def my_organizations(auth: Annotated[AuthService, Depends(get_current_auth)]):
    return [
        {"id": oid, "name": name, "role": role}
        for oid, name, role in auth.list_my_organizations()
    ]
