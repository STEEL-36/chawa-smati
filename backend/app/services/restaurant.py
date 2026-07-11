"""Re-export canonical restaurant factory (sales + invoices post to Accounts)."""

from backend.app.deps import get_restaurant_service

__all__ = ["get_restaurant_service"]
