"""Shared pytest fixtures for security tests."""

from __future__ import annotations

import pytest

from database.db import init_db


@pytest.fixture(autouse=True)
def _fresh_db():
    init_db()
    yield
