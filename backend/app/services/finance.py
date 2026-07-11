"""Re-export canonical factories from backend.app.deps (Flet-aligned wiring)."""

from backend.app.deps import get_accounts_service, get_finance_service, get_hr_service

__all__ = ["get_accounts_service", "get_finance_service", "get_hr_service"]
