"""PostgreSQL-backed background job queue (SKIP LOCKED worker pattern)."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from database.db import JobRow, get_session, engine
from sqlalchemy import text


class JobService:
    JOB_INVOICE_PDF = "invoice_pdf"
    JOB_REPORT_EXPORT = "report_export"
    JOB_UPLOAD_PROCESS = "upload_process"

    def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        *,
        organization_id: int | None = None,
        user_id: int | None = None,
    ) -> int:
        with get_session() as db:
            row = JobRow(
                organization_id=organization_id,
                user_id=user_id,
                job_type=job_type,
                status="pending",
                payload_json=json.dumps(payload or {}),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return row.id

    def get(self, job_id: int) -> dict | None:
        with get_session() as db:
            row = db.get(JobRow, job_id)
            if not row:
                return None
            return self._to_dict(row)

    def claim_next(self) -> dict | None:
        """Claim one pending job (PostgreSQL SKIP LOCKED; fallback for SQLite)."""
        with get_session() as db:
            if engine.dialect.name == "postgresql":
                db.execute(text("SET LOCAL app.worker_mode = 'true'"))
                row = (
                    db.query(JobRow)
                    .filter(JobRow.status == "pending")
                    .order_by(JobRow.created_at.asc())
                    .with_for_update(skip_locked=True)
                    .first()
                )
            else:
                row = (
                    db.query(JobRow)
                    .filter(JobRow.status == "pending")
                    .order_by(JobRow.created_at.asc())
                    .first()
                )
            if not row:
                return None
            row.status = "running"
            row.started_at = datetime.now()
            db.commit()
            db.refresh(row)
            return self._to_dict(row)

    def complete(self, job_id: int, result: dict | None = None) -> None:
        with get_session() as db:
            row = db.get(JobRow, job_id)
            if not row:
                return
            row.status = "done"
            row.result_json = json.dumps(result or {})
            row.completed_at = datetime.now()
            db.commit()

    def fail(self, job_id: int, message: str) -> None:
        with get_session() as db:
            row = db.get(JobRow, job_id)
            if not row:
                return
            row.status = "failed"
            row.error_message = (message or "Unknown error")[:2000]
            row.completed_at = datetime.now()
            db.commit()

    @staticmethod
    def _to_dict(row: JobRow) -> dict:
        try:
            payload = json.loads(row.payload_json or "{}")
        except Exception:
            payload = {}
        try:
            result = json.loads(row.result_json or "{}")
        except Exception:
            result = {}
        return {
            "id": row.id,
            "organization_id": row.organization_id,
            "user_id": row.user_id,
            "job_type": row.job_type,
            "status": row.status,
            "payload": payload,
            "result": result,
            "error_message": row.error_message or "",
            "created_at": row.created_at,
            "started_at": row.started_at,
            "completed_at": row.completed_at,
        }


def jobs_enabled() -> bool:
    if os.getenv("BIZTRACK_JOBS_ENABLED", "true").lower() not in ("1", "true", "yes"):
        return False
    # SQLite dev runs without worker.py — generate PDFs inline instead of queuing.
    try:
        from database.db import engine

        if engine.dialect.name != "postgresql":
            return False
    except Exception:
        return False
    return True
