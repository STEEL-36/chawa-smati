"""
Object storage abstraction — local disk (dev) or S3-compatible (MinIO / AWS).

Set S3_ENDPOINT for production object storage; otherwise files stay on local disk.

Direct upload: presigned PUT URLs (S3) or app-hosted PUT (local dev).
CDN: set CDN_BASE_URL for public asset URLs.
"""

from __future__ import annotations

import os
import secrets
import shutil
import tempfile
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

_LOCAL_ROOT = os.getenv("STORAGE_LOCAL_ROOT", ".")
_PRESIGN_EXPIRES = int(os.getenv("UPLOAD_PRESIGN_SECONDS", "3600"))
_MULTIPART_THRESHOLD = int(os.getenv("UPLOAD_MULTIPART_THRESHOLD_MB", "100")) * 1024 * 1024
_MULTIPART_PART_SIZE = int(os.getenv("UPLOAD_MULTIPART_PART_MB", "10")) * 1024 * 1024

from utils.path_safety import safe_join_root, safe_resolve_under_root

# Pending local direct uploads: token -> {path, max_bytes}
_local_upload_tokens: dict[str, dict[str, Any]] = {}


def _s3_enabled() -> bool:
    # Require an explicit endpoint — bucket alone must not force S3 (breaks local Docker).
    return bool((os.getenv("S3_ENDPOINT") or "").strip())


def cdn_base_url() -> str:
    return (os.getenv("CDN_BASE_URL") or "").strip().rstrip("/")


def multipart_threshold_bytes() -> int:
    return _MULTIPART_THRESHOLD


def multipart_part_size_bytes() -> int:
    return _MULTIPART_PART_SIZE


@dataclass
class PresignedUpload:
    method: str
    url: str
    headers: dict[str, str]
    storage_key: str
    stored_uri: str


@dataclass
class MultipartUploadSession:
    upload_id: str
    storage_key: str
    stored_uri: str
    part_size: int
    part_urls: list[dict[str, Any]]


class StorageBackend(ABC):
    @abstractmethod
    def put_bytes(self, key: str, data: bytes, content_type: str = "") -> str:
        """Store bytes; return storage URI or path."""

    @abstractmethod
    def put_file(self, key: str, source_path: str, content_type: str = "") -> str:
        """Copy local file into storage."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        ...

    @abstractmethod
    def delete(self, key: str) -> None:
        ...

    @abstractmethod
    def local_path(self, key: str) -> str:
        """Return a local filesystem path suitable for reading (may download temp file)."""

    @abstractmethod
    def presigned_put(
        self, key: str, *, content_type: str = "", expires: int = _PRESIGN_EXPIRES,
        max_bytes: int | None = None,
    ) -> PresignedUpload:
        ...

    @abstractmethod
    def presigned_get(
        self, key: str, *, expires: int = _PRESIGN_EXPIRES
    ) -> str:
        ...

    def read_bytes(self, key: str) -> bytes:
        path = self.local_path(key)
        with open(path, "rb") as f:
            return f.read()

    def public_url(self, key: str) -> str:
        cdn = cdn_base_url()
        norm = key.replace("\\", "/").lstrip("/")
        if cdn:
            return f"{cdn}/{quote(norm, safe='/')}"
        return self.presigned_get(norm)

    def initiate_multipart(
        self, key: str, *, size_bytes: int, content_type: str = ""
    ) -> MultipartUploadSession:
        raise NotImplementedError("Multipart upload not supported for this backend")

    def complete_multipart(
        self, key: str, upload_id: str, parts: list[dict[str, Any]]
    ) -> str:
        raise NotImplementedError("Multipart upload not supported for this backend")

    def abort_multipart(self, key: str, upload_id: str) -> None:
        return None


class LocalStorage(StorageBackend):
    def _full(self, key: str) -> str:
        return safe_join_root(_LOCAL_ROOT, key)

    def put_bytes(self, key: str, data: bytes, content_type: str = "") -> str:
        path = self._full(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def put_file(self, key: str, source_path: str, content_type: str = "") -> str:
        dest = self._full(key)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(source_path, dest)
        return dest

    def exists(self, key: str) -> bool:
        return os.path.isfile(self._full(key))

    def delete(self, key: str) -> None:
        path = self._full(key)
        if os.path.isfile(path):
            os.remove(path)

    def local_path(self, key: str) -> str:
        return self._full(key)

    def presigned_put(
        self, key: str, *, content_type: str = "", expires: int = _PRESIGN_EXPIRES,
        max_bytes: int | None = None,
    ) -> PresignedUpload:
        path = self._full(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        token = secrets.token_urlsafe(32)
        _local_upload_tokens[token] = {
            "path": path,
            "max_bytes": int(max_bytes or 0),
        }
        base = (os.getenv("PUBLIC_APP_URL") or "").strip().rstrip("/")
        if not base:
            port = os.getenv("PORT") or os.getenv("BIZTRACK_PORT") or "8080"
            base = f"http://127.0.0.1:{port}"
        url = f"{base}/api/v1/uploads/direct/{token}"
        headers = {}
        if content_type:
            headers["Content-Type"] = content_type
        return PresignedUpload(
            method="PUT",
            url=url,
            headers=headers,
            storage_key=key,
            stored_uri=path,
        )

    def presigned_get(self, key: str, *, expires: int = _PRESIGN_EXPIRES) -> str:
        from utils.download_signing import signed_download_url

        cdn = cdn_base_url()
        norm = key.replace("\\", "/").lstrip("/")
        if cdn:
            return f"{cdn}/{quote(norm, safe='/')}"
        return signed_download_url(norm, expires_in=expires)

    def resolve_direct_upload_token(self, token: str) -> dict[str, Any] | None:
        return _local_upload_tokens.get(token)

    def finish_direct_upload_token(self, token: str) -> dict[str, Any] | None:
        return _local_upload_tokens.pop(token, None)


class S3Storage(StorageBackend):
    def __init__(self):
        import boto3
        from botocore.config import Config
        from utils.security import is_production

        secret = (os.getenv("S3_SECRET_KEY") or "").strip()
        if is_production() and (not secret or secret.lower() == "biztrack"):
            raise RuntimeError("S3_SECRET_KEY must be set to a strong value in production.")

        self._bucket = (os.getenv("S3_BUCKET") or "biztrack").strip()
        endpoint = (os.getenv("S3_ENDPOINT") or "").strip() or None
        access_key = (os.getenv("S3_ACCESS_KEY") or "").strip() or "biztrack"
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret or "biztrack",
            region_name=os.getenv("S3_REGION", "us-east-1"),
            config=Config(signature_version="s3v4"),
        )
        self._cache_dir = os.path.join(tempfile.gettempdir(), "biztrack_s3_cache")
        os.makedirs(self._cache_dir, exist_ok=True)

    def _norm(self, key: str) -> str:
        return key.replace("\\", "/").lstrip("/")

    def _uri(self, key: str) -> str:
        return f"s3://{self._bucket}/{self._norm(key)}"

    def put_bytes(self, key: str, data: bytes, content_type: str = "") -> str:
        key = self._norm(key)
        extra = {"ContentType": content_type} if content_type else {}
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data, **extra)
        return self._uri(key)

    def put_file(self, key: str, source_path: str, content_type: str = "") -> str:
        key = self._norm(key)
        extra = {"ContentType": content_type} if content_type else {}
        with open(source_path, "rb") as f:
            self._client.upload_fileobj(f, self._bucket, key, ExtraArgs=extra or None)
        return self._uri(key)

    def exists(self, key: str) -> bool:
        key = self._norm(key)
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except Exception:
            return False

    def delete(self, key: str) -> None:
        key = self._norm(key)
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except Exception:
            pass

    def local_path(self, key: str) -> str:
        key = self._norm(key)
        safe = key.replace("/", "_")
        cached = os.path.join(self._cache_dir, safe)
        if os.path.isfile(cached):
            return cached
        self._client.download_file(self._bucket, key, cached)
        return cached

    def presigned_put(
        self, key: str, *, content_type: str = "", expires: int = _PRESIGN_EXPIRES,
        max_bytes: int | None = None,
    ) -> PresignedUpload:
        key = self._norm(key)
        params: dict[str, Any] = {"Bucket": self._bucket, "Key": key}
        headers: dict[str, str] = {}
        if content_type:
            params["ContentType"] = content_type
            headers["Content-Type"] = content_type
        url = self._client.generate_presigned_url(
            "put_object",
            Params=params,
            ExpiresIn=expires,
            HttpMethod="PUT",
        )
        return PresignedUpload(
            method="PUT",
            url=self._publicize_url(url),
            headers=headers,
            storage_key=key,
            stored_uri=self._uri(key),
        )

    def _publicize_url(self, url: str) -> str:
        """Rewrite internal Docker S3 endpoint to a browser-reachable host."""
        public = (os.getenv("S3_PUBLIC_ENDPOINT") or "").strip().rstrip("/")
        internal = (os.getenv("S3_ENDPOINT") or "").strip().rstrip("/")
        if public and internal and url.startswith(internal):
            return public + url[len(internal):]
        return url

    def presigned_get(self, key: str, *, expires: int = _PRESIGN_EXPIRES) -> str:
        key = self._norm(key)
        cdn = cdn_base_url()
        if cdn:
            return f"{cdn}/{quote(key, safe='/')}"
        url = self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires,
        )
        return self._publicize_url(url)

    def initiate_multipart(
        self, key: str, *, size_bytes: int, content_type: str = ""
    ) -> MultipartUploadSession:
        key = self._norm(key)
        kw: dict[str, Any] = {"Bucket": self._bucket, "Key": key}
        if content_type:
            kw["ContentType"] = content_type
        resp = self._client.create_multipart_upload(**kw)
        upload_id = resp["UploadId"]
        part_size = multipart_part_size_bytes()
        part_count = max(1, (size_bytes + part_size - 1) // part_size)
        parts = []
        for part_num in range(1, part_count + 1):
            url = self._client.generate_presigned_url(
                "upload_part",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "UploadId": upload_id,
                    "PartNumber": part_num,
                },
                ExpiresIn=_PRESIGN_EXPIRES,
                HttpMethod="PUT",
            )
            parts.append({"part_number": part_num, "url": url, "method": "PUT"})
        return MultipartUploadSession(
            upload_id=upload_id,
            storage_key=key,
            stored_uri=self._uri(key),
            part_size=part_size,
            part_urls=parts,
        )

    def complete_multipart(
        self, key: str, upload_id: str, parts: list[dict[str, Any]]
    ) -> str:
        key = self._norm(key)
        sorted_parts = sorted(parts, key=lambda p: int(p["part_number"]))
        self._client.complete_multipart_upload(
            Bucket=self._bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={
                "Parts": [
                    {"ETag": p["etag"], "PartNumber": int(p["part_number"])}
                    for p in sorted_parts
                ]
            },
        )
        return self._uri(key)

    def abort_multipart(self, key: str, upload_id: str) -> None:
        key = self._norm(key)
        try:
            self._client.abort_multipart_upload(
                Bucket=self._bucket, Key=key, UploadId=upload_id
            )
        except Exception:
            pass


_storage: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage
    if _storage is None:
        _storage = S3Storage() if _s3_enabled() else LocalStorage()
    return _storage


def storage_key(*parts: str) -> str:
    return "/".join(p.strip("/") for p in parts if p)


def resolve_stored_path(stored: str) -> str:
    """Resolve DB stored_path (local path or s3:// URI) to a readable local path."""
    raw = (stored or "").strip()
    if not raw:
        return ""
    if raw.startswith("s3://"):
        _, _, rest = raw.partition("s3://")
        _, _, key = rest.partition("/")
        return get_storage().local_path(key)
    safe = safe_resolve_under_root(_LOCAL_ROOT, raw)
    if safe:
        return safe
    return ""


def key_from_stored_uri(stored: str) -> str:
    raw = (stored or "").strip()
    if raw.startswith("s3://"):
        _, _, rest = raw.partition("s3://")
        _, _, key = rest.partition("/")
        return key
    if os.path.isabs(raw):
        root = os.path.abspath(_LOCAL_ROOT)
        abs_path = os.path.abspath(raw)
        if abs_path.startswith(root):
            return os.path.relpath(abs_path, root).replace("\\", "/")
    return raw.replace("\\", "/").lstrip("/")


def guess_content_type(filename: str) -> str:
    ext = os.path.splitext((filename or "").strip())[1].lower().lstrip(".")
    return {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
        "gif": "image/gif",
        "doc": "application/msword",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xls": "application/vnd.ms-excel",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "ppt": "application/vnd.ms-powerpoint",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "txt": "text/plain",
        "csv": "text/csv",
    }.get(ext, "application/octet-stream")


def new_upload_key(prefix: str, filename: str) -> str:
    safe = os.path.basename((filename or "file").strip()) or "file"
    return storage_key(prefix, f"{uuid.uuid4().hex}_{safe}")
