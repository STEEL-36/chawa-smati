"""
Browser direct-to-storage upload helpers (presigned URL bridge).
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable, Optional

import flet as ft

from ui.flet_files import pick_needs_file_bytes
from utils.upload_service import get_upload_service


def direct_upload_enabled(page: Any) -> bool:
    """Web clients can upload via browser bridge (bypasses Flet WebSocket for file bytes)."""
    return bool(getattr(page, "web", False))


def bridge_url(token: str) -> str:
    base = (os.getenv("PUBLIC_APP_URL") or "").strip().rstrip("/")
    if not base:
        port = os.getenv("PORT") or os.getenv("BIZTRACK_PORT") or "8080"
        base = f"http://127.0.0.1:{port}"
    return f"{base}/api/v1/uploads/bridge/{token}"


async def open_direct_upload_bridge(page: Any, session: dict) -> None:
    await page.launch_url(
        bridge_url(session["token"]),
        web_popup_window=True,
    )


def create_upload_session(
    *,
    organization_id: int | None,
    user_id: int | None,
    file_name: str,
    size_bytes: int,
    category: str,
    metadata: dict | None = None,
) -> dict:
    return get_upload_service().create_session(
        organization_id=organization_id,
        user_id=user_id,
        file_name=file_name,
        size_bytes=size_bytes,
        category=category,
        metadata=metadata,
    )


async def upload_picked_file(
    page: Any,
    *,
    organization_id: int | None,
    user_id: int | None,
    path: str | None,
    data: bytes | None,
    name: str | None,
    category: str,
    metadata: dict | None = None,
    prefer_direct: bool = True,
) -> dict:
    """
    Upload via storage pipeline.
    Web + prefer_direct: returns session for bridge (caller opens bridge / polls).
    Desktop path or bytes fallback: ingests immediately.
    """
    svc = get_upload_service()
    if path and os.path.isfile(path):
        return svc.ingest_local_file(
            organization_id=organization_id,
            user_id=user_id,
            source_path=path,
            category=category,
            metadata=metadata,
        )
    if not data or not name:
        raise ValueError("Select a valid file.")
    if prefer_direct and direct_upload_enabled(page) and len(data) > 256 * 1024:
        session = svc.create_session(
            organization_id=organization_id,
            user_id=user_id,
            file_name=name,
            size_bytes=len(data),
            category=category,
            metadata=metadata,
        )
        return session
    return svc.ingest_bytes(
        organization_id=organization_id,
        user_id=user_id,
        file_bytes=data,
        file_name=name,
        category=category,
        metadata=metadata,
    )


def session_ready_for_finalize(session: dict) -> bool:
    return session.get("status") in {"ready", "uploaded", "processing"}


def finalize_session_metadata(session: dict) -> dict:
    """Fields to persist on document rows after upload pipeline."""
    return {
        "stored_path": session.get("stored_uri") or "",
        "file_size_bytes": session.get("size_bytes") or 0,
        "thumbnail_path": session.get("thumbnail_uri") or session.get("thumbnail_key") or "",
        "scan_status": session.get("scan_status") or "pending",
        "file_name": session.get("file_name") or "",
    }


async def poll_bridge_completion(
    page: Any,
    token: str,
    on_update: Callable[[str], None],
    *,
    max_attempts: int = 60,
) -> dict | None:
    """Poll upload session after user completes bridge upload."""
    import asyncio

    svc = get_upload_service()
    for _ in range(max_attempts):
        session = svc.get_session_by_token(token)
        if session and session.get("status") not in {"pending"}:
            on_update(f"Uploaded: {session.get('file_name', '')}")
            if session.get("status") == "ready":
                return session
            if session.get("status") in {"failed", "infected"}:
                raise ValueError(session.get("error_message") or "Upload failed")
        await asyncio.sleep(1)
        page.update()
    return svc.get_session_by_token(token)
