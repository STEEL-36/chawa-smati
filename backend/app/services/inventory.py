from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from backend.app.auth.dependencies import require_module
from backend.app.deps import get_auth_service
from services.services import AuthService, InventoryService

AuthDep = Annotated[AuthService, Depends(get_auth_service)]


def get_inventory_service(auth: Annotated[AuthService, Depends(require_module("inventory"))]) -> InventoryService:
    return InventoryService(auth)
