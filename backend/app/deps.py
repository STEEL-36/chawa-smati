"""Service factory — wires legacy services with authenticated AuthService."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from backend.app.auth.dependencies import get_current_auth, require_module
from services.services import (
    AccountsService,
    AuthService,
    ClaimRoutingService,
    CompanyLogoService,
    CRMService,
    ExpenseLimitService,
    ExpenseService,
    FinanceService,
    HRService,
    InventoryService,
    InvoiceService,
    LetterTemplateService,
    SalesService,
    StaffDocumentService,
    UserManagementService,
)
from services.reporting import ReportingService
from services.restaurant_service import RestaurantService
from services.transfer_token_service import TransferTokenService


def get_auth_service(auth: Annotated[AuthService, Depends(get_current_auth)]) -> AuthService:
    return auth


def get_inventory_service(auth: Annotated[AuthService, Depends(require_module("inventory"))]) -> InventoryService:
    return InventoryService(auth)


def get_transfer_token_service(
    auth: Annotated[AuthService, Depends(require_module("inventory"))],
) -> TransferTokenService:
    inv = InventoryService(auth)
    accounts = AccountsService(auth)
    sales = SalesService(inv, auth, accounts=accounts)
    return TransferTokenService(auth, inventory_service=inv, accounts_service=accounts, sales_service=sales)


def get_inventory_lookup(auth: Annotated[AuthService, Depends(get_current_auth)]) -> InventoryService:
    """Inventory read/write for cross-module flows (invoices/sales) without requiring inventory module."""
    return InventoryService(auth)


def get_sales_service(auth: Annotated[AuthService, Depends(require_module("sales"))]) -> SalesService:
    inv = InventoryService(auth)
    accounts = AccountsService(auth)
    return SalesService(inv, auth, accounts=accounts)


def get_sales_lookup(auth: Annotated[AuthService, Depends(get_current_auth)]) -> SalesService:
    """Sales ops for manager/users discount flows without requiring sales module on the HTTP dep."""
    inv = InventoryService(auth)
    accounts = AccountsService(auth)
    return SalesService(inv, auth, accounts=accounts)


def get_expense_limit_service(auth: Annotated[AuthService, Depends(get_current_auth)]) -> ExpenseLimitService:
    return ExpenseLimitService(auth)


def get_expense_service(auth: Annotated[AuthService, Depends(require_module("expenses"))]) -> ExpenseService:
    return ExpenseService(ExpenseLimitService(auth), auth)


def get_finance_service(auth: Annotated[AuthService, Depends(require_module("dashboard"))]) -> FinanceService:
    inv = InventoryService(auth)
    accounts = AccountsService(auth)
    sales = SalesService(inv, auth, accounts=accounts)
    expenses = ExpenseService(ExpenseLimitService(auth), auth)
    hr = HRService(auth)
    return FinanceService(sales, expenses, hr)


def get_invoice_service(auth: Annotated[AuthService, Depends(require_module("invoices"))]) -> InvoiceService:
    accounts = AccountsService(auth)
    return InvoiceService(auth, accounts=accounts)


def get_accounts_service(auth: Annotated[AuthService, Depends(require_module("accounts"))]) -> AccountsService:
    """
    Mirror Flet main.py: bind Finance so Accounts P&L reflects sales + expenses
    (not only GL balances). Sales still posts journals via the same AccountsService.
    """
    accounts = AccountsService(auth)
    inv = InventoryService(auth)
    sales = SalesService(inv, auth, accounts=accounts)
    expenses = ExpenseService(ExpenseLimitService(auth), auth)
    hr = HRService(auth)
    finance = FinanceService(sales, expenses, hr)
    accounts.set_finance_service(finance)
    return accounts


def get_hr_service(auth: Annotated[AuthService, Depends(require_module("hr"))]) -> HRService:
    return HRService(auth)


def get_hr_lookup(auth: Annotated[AuthService, Depends(get_current_auth)]) -> HRService:
    """HR data for cross-module flows (claims, accounts dept reports) without requiring hr module."""
    return HRService(auth)


def get_users_service(auth: Annotated[AuthService, Depends(require_module("users"))]) -> UserManagementService:
    return UserManagementService(auth)


def get_user_lookup(auth: Annotated[AuthService, Depends(get_current_auth)]) -> UserManagementService:
    """User lookup for cross-module flows (e.g. sales discount allowance) without requiring users module."""
    return UserManagementService(auth)


def get_documents_service(auth: Annotated[AuthService, Depends(require_module("documents"))]) -> StaffDocumentService:
    return StaffDocumentService(auth)


def get_templates_service(auth: Annotated[AuthService, Depends(require_module("documents"))]) -> LetterTemplateService:
    """Letter templates are readable by anyone with Documents; upload/delete still gated to HR/admin in routes."""
    return LetterTemplateService(auth)


def get_claim_routing_service(auth: Annotated[AuthService, Depends(get_current_auth)]) -> ClaimRoutingService:
    """Service allows settings|claims; HTTP routes add their own module gates where needed."""
    return ClaimRoutingService(auth)


def get_accounts_expense_limit_service(
    auth: Annotated[AuthService, Depends(require_module("accounts"))],
) -> ExpenseLimitService:
    """Accounts (accountant) manages expense limits like Flet Accounts → limits panel."""
    return ExpenseLimitService(auth)


def get_logo_service(auth: Annotated[AuthService, Depends(require_module("settings"))]) -> CompanyLogoService:
    return CompanyLogoService(auth)


def get_reporting_service(auth: Annotated[AuthService, Depends(get_current_auth)]) -> ReportingService:
    return ReportingService(auth)


def get_restaurant_service(auth: Annotated[AuthService, Depends(require_module("restaurant"))]) -> RestaurantService:
    inv = InventoryService(auth)
    accounts = AccountsService(auth)
    sales = SalesService(inv, auth, accounts=accounts)
    invoices = InvoiceService(auth, accounts=accounts)
    return RestaurantService(auth, sales=sales, invoices=invoices, inventory=inv)


def get_crm_service(auth: Annotated[AuthService, Depends(require_module("crm"))]) -> CRMService:
    return CRMService(auth)


def get_services_job_card_service(
    auth: Annotated[AuthService, Depends(require_module("services"))],
):
    from services.service_job_cards import ServicesJobCardService

    return ServicesJobCardService(auth)
