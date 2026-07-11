"""Database bootstrap — reuses existing SQLAlchemy layer."""

from __future__ import annotations

from backend.app.core.paths import ROOT  # noqa: F401

from database.db import Base, engine, get_session, init_db  # noqa: E402

__all__ = ["Base", "engine", "get_session", "init_db"]
