"""API v1 router aggregation."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.v1 import (
    accounts,
    auth,
    claims,
    crm,
    dashboard,
    documents,
    expenses,
    hr,
    inventory,
    invoices,
    manager,
    organizations,
    platform,
    public,
    reports,
    restaurant,
    sales,
    services_mgmt,
    settings,
    uploads,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(dashboard.router)
api_router.include_router(inventory.router)
api_router.include_router(sales.router)
api_router.include_router(expenses.router)
api_router.include_router(invoices.router)
api_router.include_router(accounts.router)
api_router.include_router(hr.router)
api_router.include_router(users.router)
api_router.include_router(documents.router)
api_router.include_router(claims.router)
api_router.include_router(settings.router)
api_router.include_router(crm.router)
api_router.include_router(restaurant.router)
api_router.include_router(manager.router)
api_router.include_router(reports.router)
api_router.include_router(uploads.router)
api_router.include_router(public.router)
api_router.include_router(services_mgmt.router)
api_router.include_router(platform.router)
