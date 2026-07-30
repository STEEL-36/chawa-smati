"""
Platform notification / webhook delivery — additive outbox.

Never fails the calling transaction: errors are recorded on the outbox row.
Retail tenants with no automation rules never hit this path.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any

from utils.audit import audit_log

OUTBOX_DIR = os.path.join("uploads", "platform_outbox")


def _ensure_dir() -> str:
    os.makedirs(OUTBOX_DIR, exist_ok=True)
    return OUTBOX_DIR


def _write_outbox(channel: str, payload: dict[str, Any], status: str = "queued") -> str:
    _ensure_dir()
    ts = datetime.now().strftime("%Y%m%d%H%M%S%f")
    fname = f"{channel}_{ts}.json"
    path = os.path.join(OUTBOX_DIR, fname)
    record = {
        "channel": channel,
        "status": status,
        "created_at": datetime.now().isoformat(),
        "payload": payload,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    return path


def deliver_notification(
    *,
    org_id: int,
    user_id: int | None,
    message_key: str,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "organization_id": org_id,
        "message_key": message_key,
        "context": context or {},
    }
    path = _write_outbox("notification", payload, status="logged")
    try:
        audit_log(
            "platform.notification",
            organization_id=org_id,
            user_id=user_id,
            resource_type="notification",
            resource_id=message_key[:120],
            details=json.dumps(payload)[:1000],
        )
    except Exception:
        pass
    return {"ok": True, "channel": "notification", "outbox": path, "message_key": message_key}


def deliver_email(
    *,
    org_id: int,
    user_id: int | None,
    to: str,
    subject: str,
    body: str,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Queue email to outbox. Optional SMTP if PLATFORM_SMTP_HOST is set.
    """
    payload = {
        "organization_id": org_id,
        "to": to,
        "subject": subject,
        "body": body,
        "context": context or {},
    }
    status = "queued"
    detail = ""
    host = (os.getenv("PLATFORM_SMTP_HOST") or "").strip()
    if host and to:
        try:
            import smtplib
            from email.mime.text import MIMEText

            port = int(os.getenv("PLATFORM_SMTP_PORT") or "587")
            user = os.getenv("PLATFORM_SMTP_USER") or ""
            password = os.getenv("PLATFORM_SMTP_PASSWORD") or ""
            sender = os.getenv("PLATFORM_SMTP_FROM") or user or "noreply@localhost"
            msg = MIMEText(body or "", "plain", "utf-8")
            msg["Subject"] = subject or "Notification"
            msg["From"] = sender
            msg["To"] = to
            with smtplib.SMTP(host, port, timeout=15) as smtp:
                smtp.ehlo()
                if os.getenv("PLATFORM_SMTP_TLS", "1") != "0":
                    smtp.starttls()
                    smtp.ehlo()
                if user:
                    smtp.login(user, password)
                smtp.sendmail(sender, [to], msg.as_string())
            status = "sent"
        except Exception as exc:
            status = "failed"
            detail = str(exc)[:500]
            payload["error"] = detail
    path = _write_outbox("email", payload, status=status)
    try:
        audit_log(
            "platform.email",
            organization_id=org_id,
            user_id=user_id,
            resource_type="email",
            resource_id=(to or "")[:120],
            details=f"{status}: {subject}"[:1000],
        )
    except Exception:
        pass
    return {"ok": status != "failed", "channel": "email", "status": status, "outbox": path, "error": detail or None}


def deliver_sms(
    *,
    org_id: int,
    user_id: int | None,
    to: str,
    message: str,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Queue SMS. Optional webhook gateway via PLATFORM_SMS_WEBHOOK_URL."""
    payload = {
        "organization_id": org_id,
        "to": to,
        "message": message,
        "context": context or {},
    }
    status = "queued"
    detail = ""
    url = (os.getenv("PLATFORM_SMS_WEBHOOK_URL") or "").strip()
    if url and to:
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                payload["response_code"] = getattr(resp, "status", 200)
            status = "sent"
        except Exception as exc:
            status = "failed"
            detail = str(exc)[:500]
            payload["error"] = detail
    path = _write_outbox("sms", payload, status=status)
    return {"ok": status != "failed", "channel": "sms", "status": status, "outbox": path, "error": detail or None}


def deliver_webhook(
    *,
    org_id: int,
    user_id: int | None,
    url: str,
    payload: dict[str, Any] | None = None,
    method: str = "POST",
) -> dict[str, Any]:
    body = {
        "organization_id": org_id,
        "event": "platform.webhook",
        "data": payload or {},
        "sent_at": datetime.now().isoformat(),
    }
    status = "queued"
    detail = ""
    url = (url or "").strip()
    if url.startswith("http://") or url.startswith("https://"):
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "TibaERP-Platform/1.0"},
                method=(method or "POST").upper(),
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                body["response_code"] = getattr(resp, "status", 200)
            status = "sent"
        except urllib.error.HTTPError as exc:
            status = "failed"
            detail = f"HTTP {exc.code}"
            body["error"] = detail
        except Exception as exc:
            status = "failed"
            detail = str(exc)[:500]
            body["error"] = detail
    else:
        status = "queued"
        body["note"] = "No valid URL — stored in outbox only"
    path = _write_outbox("webhook", {**body, "url": url}, status=status)
    try:
        audit_log(
            "platform.webhook",
            organization_id=org_id,
            user_id=user_id,
            resource_type="webhook",
            resource_id=(url or "")[:120],
            details=status[:200],
        )
    except Exception:
        pass
    return {"ok": status != "failed", "channel": "webhook", "status": status, "outbox": path, "error": detail or None}


def queue_background_job(
    *,
    org_id: int,
    job_type: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    path = _write_outbox(
        "job",
        {"organization_id": org_id, "job_type": job_type, "payload": payload or {}},
        status="queued",
    )
    return {"ok": True, "channel": "job", "status": "queued", "outbox": path, "job_type": job_type}


def list_recent_outbox(limit: int = 50) -> list[dict[str, Any]]:
    if not os.path.isdir(OUTBOX_DIR):
        return []
    files = sorted(
        (os.path.join(OUTBOX_DIR, f) for f in os.listdir(OUTBOX_DIR) if f.endswith(".json")),
        key=lambda p: os.path.getmtime(p),
        reverse=True,
    )
    out = []
    for path in files[: max(1, min(limit, 200))]:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            data["_file"] = os.path.basename(path)
            out.append(data)
        except Exception:
            continue
    return out
