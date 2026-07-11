"""Service layer — facades over legacy business logic."""

from backend.app.services.inventory import get_inventory_service
from backend.app.services.sales import get_sales_service
from backend.app.services.finance import get_finance_service
from backend.app.services.accounts import get_accounts_service
from backend.app.services.hr import get_hr_service
from backend.app.services.restaurant import get_restaurant_service
from backend.app.services.reporting import get_reporting_service

__all__ = [
    "get_inventory_service",
    "get_sales_service",
    "get_finance_service",
    "get_accounts_service",
    "get_hr_service",
    "get_restaurant_service",
    "get_reporting_service",
]
