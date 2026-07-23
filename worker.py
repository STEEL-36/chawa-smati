#!/usr/bin/env python3
"""Background worker — processes PDF and export jobs from PostgreSQL queue."""

from __future__ import annotations

import json
import os
import sys
import time
import traceback

# Ensure project root on path
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from database.db import init_db  # noqa: E402
from services.job_service import JobService  # noqa: E402
from utils.app_branding import APP_NAME  # noqa: E402


def _run_invoice_pdf(payload: dict) -> dict:
    from services.services import AuthService, InvoiceService, _u_from_row

    org_id = int(payload["organization_id"])
    user_id = int(payload.get("user_id") or 0)
    invoice_id = int(payload["invoice_id"])
    kwargs = payload.get("export_kwargs") or {}

    auth = AuthService()
    auth._organization_id = org_id
    from database.tenant_context import set_tenant_org_id

    set_tenant_org_id(org_id)
    if user_id:
        from database.db import UserRow, get_session

        with get_session() as db:
            u = db.get(UserRow, user_id)
            if u:
                auth._user = _u_from_row(u, None)

    svc = InvoiceService(auth)
    inv = svc.export_pdf(invoice_id, **kwargs)
    return {"pdf_path": getattr(inv, "pdf_path", ""), "invoice_id": invoice_id}


def _run_upload_process(payload: dict) -> dict:
    from utils.upload_service import get_upload_service

    session_id = int(payload["session_id"])
    return get_upload_service().process_session(session_id)


_HANDLERS = {
    JobService.JOB_INVOICE_PDF: _run_invoice_pdf,
    JobService.JOB_UPLOAD_PROCESS: _run_upload_process,
}


def process_one() -> bool:
    jobs = JobService()
    job = jobs.claim_next()
    if not job:
        return False
    handler = _HANDLERS.get(job["job_type"])
    if not handler:
        jobs.fail(job["id"], f"Unknown job type: {job['job_type']}")
        return True
    try:
        result = handler(job["payload"])
        jobs.complete(job["id"], result)
    except Exception as exc:
        jobs.fail(job["id"], str(exc))
        traceback.print_exc()
    return True


def main() -> None:
    init_db()
    poll = float(os.getenv("WORKER_POLL_SECONDS", "2"))
    print(f"[worker] {APP_NAME} job worker started (poll={poll}s)")
    while True:
        worked = process_one()
        if not worked:
            time.sleep(poll)


if __name__ == "__main__":
    main()
