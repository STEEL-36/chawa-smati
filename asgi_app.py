"""Combined FastAPI app: upload API + Flet UI."""

from __future__ import annotations

import os
import socket

import uvicorn
from contextlib import asynccontextmanager

import flet.fastapi as flet_fastapi
from fastapi import FastAPI

from api.security_middleware import SecurityHeadersMiddleware
from api.upload_routes import router as upload_router


def _local_ipv4_addresses() -> list[str]:
    out: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and ip not in out:
                out.append(ip)
    except OSError:
        pass
    return out


def create_asgi_app(main_fn):
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await flet_fastapi.app_manager.start()
        yield
        await flet_fastapi.app_manager.shutdown()

    app = FastAPI(lifespan=lifespan, title="Chawa Smati")
    app.add_middleware(SecurityHeadersMiddleware)
    app.include_router(upload_router, prefix="/api/v1")
    os.makedirs("uploads", exist_ok=True)
    # uploads/ is NOT publicly mounted — use signed /api/v1/uploads/file/... URLs
    app.mount(
        "/",
        flet_fastapi.app(main_fn, assets_dir="assets", app_name="chawa_smati"),
    )
    return app


def run_server(main_fn, *, host: str, port: int) -> None:
    from utils.app_branding import APP_NAME

    app = create_asgi_app(main_fn)
    print(f"{APP_NAME} web (this PC):  http://127.0.0.1:{port}/")
    for ip in _local_ipv4_addresses():
        print(f"{APP_NAME} web (network):  http://{ip}:{port}/")
    print(f"Direct upload API: http://127.0.0.1:{port}/api/v1/uploads/")
    print(f"Listening on {host}:{port}")
    os.environ.setdefault("PUBLIC_APP_URL", f"http://127.0.0.1:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
