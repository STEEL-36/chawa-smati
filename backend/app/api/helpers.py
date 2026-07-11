"""Shared API helpers."""

from __future__ import annotations

from fastapi import HTTPException

from backend.app.core.serialize import to_jsonable


def api_call(fn, *args, status: int = 400, **kwargs):
    try:
        return to_jsonable(fn(*args, **kwargs))
    except ValueError as exc:
        raise HTTPException(status_code=status, detail=str(exc)) from exc