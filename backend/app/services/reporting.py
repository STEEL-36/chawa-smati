from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from backend.app.auth.dependencies import get_current_auth
from services.services import AuthService
from services.reporting import ReportingService


def get_reporting_service(auth: Annotated[AuthService, Depends(get_current_auth)]) -> ReportingService:
    return ReportingService(auth)
