"""Direct-to-storage upload sessions, quotas, post-upload processing."""

from __future__ import annotations

import json
import os
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from database.db import UploadSessionRow, get_session
from utils.file_limits import (
    DOCUMENT_MAX_BYTES,
    IMAGE_MAX_BYTES,
    LOGO_MAX_BYTES,
)
from utils.security import validate_upload_extension
from utils.storage import (
    get_storage,
    guess_content_type,
    multipart_threshold_bytes,
    new_upload_key,
    storage_key,
)
from utils.upload_quota import add_usage, check_quota, remove_usage

_CATEGORY_LIMITS = {
    "document": DOCUMENT_MAX_BYTES,
    "staff_doc": DOCUMENT_MAX_BYTES,
    "template": DOCUMENT_MAX_BYTES,
    "account_doc": DOCUMENT_MAX_BYTES,
    "logo": LOGO_MAX_BYTES,
    "image": IMAGE_MAX_BYTES,
}

_CATEGORY_PREFIX = {
    "document": "uploads/documents",
    "staff_doc": "uploads/staff_docs",
    "template": "uploads/templates",
    "account_doc": "uploads/account_documents",
    "logo": "uploads/logos",
    "image": "uploads/images",
}

_SESSION_HOURS = int(os.getenv("UPLOAD_SESSION_HOURS", "2"))


def _max_bytes(category: str) -> int:
    return _CATEGORY_LIMITS.get(category, DOCUMENT_MAX_BYTES)


def _prefix(category: str, organization_id: int | None) -> str:
    base = _CATEGORY_PREFIX.get(category, "uploads/misc")
    if organization_id:
        return storage_key(base, f"org_{organization_id}")
    return base


class UploadService:
  def create_session(
      self,
      *,
      organization_id: int | None,
      user_id: int | None,
      file_name: str,
      size_bytes: int,
      category: str = "document",
      metadata: dict[str, Any] | None = None,
  ) -> dict[str, Any]:
      category = (category or "document").strip().lower()
      limit = _max_bytes(category)
      if size_bytes <= 0:
          raise ValueError("File size must be greater than zero.")
      if size_bytes > limit:
          raise ValueError(
              f"File exceeds maximum size ({limit // (1024 * 1024)} MB) for {category}."
          )
      safe_name = validate_upload_extension(file_name, label="File")
      check_quota(organization_id, size_bytes)
      content_type = guess_content_type(safe_name)
      key = new_upload_key(_prefix(category, organization_id), safe_name)
      storage = get_storage()
      token = secrets.token_urlsafe(32)
      expires = datetime.now() + timedelta(hours=_SESSION_HOURS)
      use_multipart = size_bytes >= multipart_threshold_bytes() and hasattr(
          storage, "initiate_multipart"
      )
      upload_mode = "multipart" if use_multipart else "single"
      multipart_upload_id = ""
      upload_payload: dict[str, Any]

      if use_multipart:
          try:
              mp = storage.initiate_multipart(
                  key, size_bytes=size_bytes, content_type=content_type
              )
              multipart_upload_id = mp.upload_id
              stored_uri = mp.stored_uri
              upload_payload = {
                  "mode": "multipart",
                  "upload_id": mp.upload_id,
                  "part_size": mp.part_size,
                  "parts": mp.part_urls,
              }
          except NotImplementedError:
              use_multipart = False
              upload_mode = "single"
              presigned = storage.presigned_put(
                  key, content_type=content_type, max_bytes=size_bytes
              )
              stored_uri = presigned.stored_uri
              upload_payload = {
                  "mode": "single",
                  "method": presigned.method,
                  "url": presigned.url,
                  "headers": presigned.headers,
              }
      else:
          presigned = storage.presigned_put(
              key, content_type=content_type, max_bytes=size_bytes
          )
          stored_uri = presigned.stored_uri
          upload_payload = {
              "mode": "single",
              "method": presigned.method,
              "url": presigned.url,
              "headers": presigned.headers,
          }

      with get_session() as db:
          row = UploadSessionRow(
              organization_id=organization_id,
              user_id=user_id,
              session_token=token,
              category=category,
              file_name=safe_name,
              content_type=content_type,
              size_bytes=size_bytes,
              storage_key=key,
              stored_uri=stored_uri,
              upload_mode=upload_mode,
              multipart_upload_id=multipart_upload_id,
              status="pending",
              scan_status="pending",
              metadata_json=json.dumps(metadata or {}),
              expires_at=expires,
          )
          db.add(row)
          db.commit()
          db.refresh(row)
          return self._session_dict(row, upload_payload)

  def get_session(self, session_id: int, *, token: str | None = None) -> dict | None:
      with get_session() as db:
          row = db.get(UploadSessionRow, session_id)
          if not row:
              return None
          if token and row.session_token != token:
              return None
          return self._session_dict(row)

  def get_session_by_token(self, token: str) -> dict | None:
      with get_session() as db:
          row = (
              db.query(UploadSessionRow)
              .filter_by(session_token=token)
              .order_by(UploadSessionRow.id.desc())
              .first()
          )
          if not row:
              return None
          return self._session_dict(row)

  def mark_uploaded(
      self,
      session_id: int,
      *,
      token: str,
      multipart_parts: list[dict[str, Any]] | None = None,
  ) -> dict:
      with get_session() as db:
          row = db.get(UploadSessionRow, session_id)
          if not row or row.session_token != token:
              raise ValueError("Invalid upload session.")
          if row.expires_at and row.expires_at < datetime.now():
              raise ValueError("Upload session expired.")
          if row.status not in {"pending", "uploaded"}:
              raise ValueError(f"Upload session is {row.status}.")

          storage = get_storage()
          if row.upload_mode == "multipart" and multipart_parts:
              row.stored_uri = storage.complete_multipart(
                  row.storage_key, row.multipart_upload_id, multipart_parts
              )
          elif not storage.exists(row.storage_key):
              raise ValueError("File not found in storage. Upload may have failed.")

          row.status = "uploaded"
          db.commit()
          db.refresh(row)

      self._enqueue_processing(session_id)
      refreshed = self.get_session(session_id, token=token)
      return refreshed or {}

  def ingest_local_file(
      self,
      *,
      organization_id: int | None,
      user_id: int | None,
      source_path: str,
      category: str = "document",
      metadata: dict[str, Any] | None = None,
  ) -> dict:
      """Desktop path upload: stream file into storage without browser bridge."""
      size_bytes = os.path.getsize(source_path)
      file_name = os.path.basename(source_path)
      session = self.create_session(
          organization_id=organization_id,
          user_id=user_id,
          file_name=file_name,
          size_bytes=size_bytes,
          category=category,
          metadata=metadata,
      )
      storage = get_storage()
      content_type = guess_content_type(file_name)
      stored_uri = storage.put_file(session["storage_key"], source_path, content_type=content_type)
      with get_session() as db:
          row = db.get(UploadSessionRow, session["id"])
          if row:
              row.stored_uri = stored_uri
              row.status = "uploaded"
              db.commit()
      self._enqueue_processing(session["id"])
      return self.get_session(session["id"], token=session["token"]) or session

  def ingest_bytes(
      self,
      *,
      organization_id: int | None,
      user_id: int | None,
      file_bytes: bytes,
      file_name: str,
      category: str = "document",
      metadata: dict[str, Any] | None = None,
  ) -> dict:
      """Fallback when browser cannot direct-upload (small files / dev)."""
      session = self.create_session(
          organization_id=organization_id,
          user_id=user_id,
          file_name=file_name,
          size_bytes=len(file_bytes),
          category=category,
          metadata=metadata,
      )
      storage = get_storage()
      content_type = guess_content_type(file_name)
      stored_uri = storage.put_bytes(
          session["storage_key"], file_bytes, content_type=content_type
      )
      with get_session() as db:
          row = db.get(UploadSessionRow, session["id"])
          if row:
              row.stored_uri = stored_uri
              row.status = "uploaded"
              db.commit()
      self._enqueue_processing(session["id"])
      return self.get_session(session["id"], token=session["token"]) or session

  def wait_ready(self, session_id: int, *, timeout_seconds: float = 30.0) -> dict:
      import time

      deadline = time.time() + timeout_seconds
      while time.time() < deadline:
          data = self.get_session(session_id)
          if not data:
              raise ValueError("Upload session not found.")
          if data["status"] in {"ready", "failed", "infected"}:
              return data
          time.sleep(0.5)
      data = self.get_session(session_id)
      if data:
          return data
      raise ValueError("Upload processing timed out.")

  def process_session(self, session_id: int) -> dict:
      """Virus scan, thumbnails, quota — run in worker or inline."""
      with get_session() as db:
          row = db.get(UploadSessionRow, session_id)
          if not row:
              raise ValueError("Session not found")
          if row.status not in {"uploaded", "processing"}:
              return self._session_dict(row)
          row.status = "processing"
          key = row.storage_key
          file_name = row.file_name
          category = row.category
          db.commit()

      storage = get_storage()
      local_path = storage.local_path(key)
      from utils.file_magic import validate_file_magic

      ext = os.path.splitext(file_name or "")[1].lower().lstrip(".")
      try:
          validate_file_magic(local_path, expected_ext=ext, label="Upload")
      except ValueError as exc:
          storage.delete(key)
          with get_session() as db:
              row = db.get(UploadSessionRow, session_id)
              if row:
                  row.status = "failed"
                  row.error_message = str(exc)[:500]
                  row.completed_at = datetime.now()
                  db.commit()
          raise
      from utils.virus_scan import scan_file, scan_strict_mode

      scan_status, scan_detail = scan_file(local_path)
      if scan_status == "skipped" and scan_strict_mode():
          storage.delete(key)
          err = "Virus scanning is required but not available."
          with get_session() as db:
              row = db.get(UploadSessionRow, session_id)
              if row:
                  row.status = "failed"
                  row.scan_status = scan_status
                  row.scan_detail = scan_detail
                  row.error_message = err
                  row.completed_at = datetime.now()
                  db.commit()
          raise ValueError(err)
      thumb_key = ""
      thumb_uri = ""
      if scan_status != "infected":
          from utils.image_processing import (
              generate_thumbnail_file,
              is_image_filename,
              resize_image_bytes,
          )

          if category == "logo" and is_image_filename(file_name):
              try:
                  with open(local_path, "rb") as fh:
                      raw = fh.read()
                  resized, resized_ct = resize_image_bytes(raw)
                  stored_uri = storage.put_bytes(key, resized, content_type=resized_ct)
                  with get_session() as db:
                      r2 = db.get(UploadSessionRow, session_id)
                      if r2:
                          r2.stored_uri = stored_uri
                          db.commit()
              except Exception:
                  pass
          if is_image_filename(file_name):
              try:
                  thumb_bytes, thumb_ct = generate_thumbnail_file(local_path)
                  thumb_key = storage_key(
                      os.path.dirname(key),
                      f"thumb_{uuid.uuid4().hex}.webp",
                  )
                  thumb_uri = storage.put_bytes(thumb_key, thumb_bytes, content_type=thumb_ct)
              except Exception:
                  pass

      final_status = "ready"
      error_message = ""
      if scan_status == "infected":
          final_status = "infected"
          storage.delete(key)
          if thumb_uri:
              storage.delete(thumb_key)
      elif scan_status == "error" and scan_strict_mode():
          final_status = "failed"
          error_message = scan_detail
      else:
          error_message = ""

      with get_session() as db:
          row = db.get(UploadSessionRow, session_id)
          if not row:
              raise ValueError("Session not found")
          row.scan_status = scan_status
          row.scan_detail = scan_detail
          row.thumbnail_key = thumb_key
          row.thumbnail_uri = thumb_uri
          row.status = final_status
          if error_message:
              row.error_message = error_message
          row.completed_at = datetime.now()
          if final_status == "ready":
              add_usage(row.organization_id, row.size_bytes)
          db.commit()
          db.refresh(row)
          if final_status == "infected":
              raise ValueError("File failed virus scan and was rejected.")
          return self._session_dict(row)

  def cancel_session(self, session_id: int, *, token: str) -> None:
      with get_session() as db:
          row = db.get(UploadSessionRow, session_id)
          if not row or row.session_token != token:
              return
          if row.status == "ready":
              remove_usage(row.organization_id, row.size_bytes)
          storage = get_storage()
          if row.upload_mode == "multipart" and row.multipart_upload_id:
              storage.abort_multipart(row.storage_key, row.multipart_upload_id)
          elif storage.exists(row.storage_key):
              storage.delete(row.storage_key)
          if row.thumbnail_key:
              storage.delete(row.thumbnail_key)
          row.status = "failed"
          row.error_message = "Cancelled"
          db.commit()

  def _enqueue_processing(self, session_id: int) -> None:
      org_id = None
      user_id = None
      with get_session() as db:
          row = db.get(UploadSessionRow, session_id)
          if row:
              org_id = row.organization_id
              user_id = row.user_id
      if os.getenv("BIZTRACK_JOBS_ENABLED", "true").lower() in {"1", "true", "yes"}:
          try:
              from services.job_service import JobService

              JobService().enqueue(
                  JobService.JOB_UPLOAD_PROCESS,
                  {"session_id": session_id},
                  organization_id=org_id,
                  user_id=user_id,
              )
              return
          except Exception:
              pass
      try:
          self.process_session(session_id)
      except Exception:
          pass

  def _session_dict(
      self, row: UploadSessionRow, upload_payload: dict | None = None
  ) -> dict:
      storage = get_storage()
      public_url = ""
      if row.storage_key and row.status == "ready":
          try:
              public_url = storage.public_url(row.storage_key)
          except Exception:
              public_url = ""
      thumb_url = ""
      if row.thumbnail_key:
          try:
              thumb_url = storage.public_url(row.thumbnail_key)
          except Exception:
              thumb_url = ""
      data = {
          "id": row.id,
          "token": row.session_token,
          "organization_id": row.organization_id,
          "user_id": row.user_id,
          "category": row.category,
          "file_name": row.file_name,
          "content_type": row.content_type,
          "size_bytes": row.size_bytes,
          "storage_key": row.storage_key,
          "stored_uri": row.stored_uri,
          "thumbnail_uri": row.thumbnail_uri or row.thumbnail_key,
          "upload_mode": row.upload_mode,
          "status": row.status,
          "scan_status": row.scan_status,
          "scan_detail": row.scan_detail,
          "metadata": json.loads(row.metadata_json or "{}"),
          "error_message": row.error_message,
          "public_url": public_url,
          "thumbnail_url": thumb_url,
          "expires_at": row.expires_at.isoformat() if row.expires_at else None,
      }
      if upload_payload:
          data["upload"] = upload_payload
      return data


_upload_service: UploadService | None = None


def get_upload_service() -> UploadService:
    global _upload_service
    if _upload_service is None:
        _upload_service = UploadService()
    return _upload_service
