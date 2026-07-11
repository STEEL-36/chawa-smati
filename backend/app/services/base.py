"""Repository base — SQLAlchemy session helpers for future extraction."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Generator, TypeVar

from sqlalchemy.orm import Session

from database.db import get_session

T = TypeVar("T")


class BaseRepository:
    """Thin wrapper around existing get_session() context manager."""

    @staticmethod
    @contextmanager
    def session() -> Generator[Session, None, None]:
        with get_session() as db:
            yield db
