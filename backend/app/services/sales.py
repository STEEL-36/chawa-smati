"""Re-export canonical sales factory (includes Accounts GL posting)."""

from backend.app.deps import get_sales_service

__all__ = ["get_sales_service"]
