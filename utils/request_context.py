"""Per-request context (client IP for audit logging)."""

from __future__ import annotations

from contextvars import ContextVar

_client_ip: ContextVar[str] = ContextVar("client_ip", default="")


def set_client_ip(ip: str | None) -> None:
    _client_ip.set((ip or "").strip()[:64])


def get_client_ip() -> str:
    return _client_ip.get()


def clear_client_ip() -> None:
    _client_ip.set("")
