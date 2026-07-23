"""FastAPI application entry — TibaERP SaaS API."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.security_middleware import SecurityHeadersMiddleware
from api.upload_routes import router as upload_router
from backend.app.api.v1.router import api_router
from backend.app.core.config import get_settings
from backend.app.core.database import init_db
from backend.app.middleware.impersonation import ImpersonationReadOnlyMiddleware
from backend.app.middleware.tenant import TenantContextMiddleware
from backend.app.platform.router import router as platform_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    os.makedirs("uploads", exist_ok=True)
    yield


def create_api_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        # Dev/LAN: allow private-network Vite origins when not using the proxy.
        allow_origin_regex=(
            None
            if settings.environment in {"prod", "production"}
            else r"https?://("
            r"localhost|127\.0\.0\.1|"
            r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
            r"192\.168\.\d{1,3}\.\d{1,3}|"
            r"172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}"
            r")(:\d+)?"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(TenantContextMiddleware)
    app.add_middleware(ImpersonationReadOnlyMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    app.include_router(platform_router, prefix=settings.api_v1_prefix)
    app.include_router(upload_router, prefix=settings.api_v1_prefix)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "tibaerp-api"}

    return app


app = create_api_app()
