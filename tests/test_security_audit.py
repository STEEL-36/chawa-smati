"""Audit log immutability and IP capture tests."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from database.db import AuditLogRow, get_session
from utils.audit import audit_log
from utils.request_context import set_client_ip


def test_audit_log_records_ip():
    set_client_ip("203.0.113.10")
    audit_log("test.ip_capture", organization_id=1, user_id=1)
    with get_session() as db:
        row = db.execute(
            select(AuditLogRow).where(AuditLogRow.action == "test.ip_capture")
        ).scalars().first()
        assert row is not None
        assert row.ip_address == "203.0.113.10"


def test_audit_logs_are_immutable():
    audit_log("test.immutable", organization_id=1)
    with get_session() as db:
        row = db.execute(
            select(AuditLogRow).where(AuditLogRow.action == "test.immutable")
        ).scalars().first()
        assert row is not None
        row.details = "tampered"
        with pytest.raises(ValueError, match="immutable"):
            db.commit()
        db.rollback()
