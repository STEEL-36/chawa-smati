"""TOTP MFA scaffold (optional per-user second factor)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time


def mfa_required_globally() -> bool:
    return os.getenv("MFA_REQUIRED", "false").strip().lower() in {"1", "true", "yes", "on"}


def generate_totp_secret() -> str:
    """Base32 secret suitable for authenticator apps."""
    raw = secrets.token_bytes(20)
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def _totp_at(secret_b32: str, counter: int, digits: int = 6) -> str:
    pad = "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(secret_b32.upper() + pad, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code % (10**digits)).zfill(digits)


def verify_totp(secret_b32: str, code: str, *, window: int = 1) -> bool:
    if not secret_b32 or not code:
        return False
    code = str(code).strip()
    if not code.isdigit() or len(code) not in {6, 8}:
        return False
    step = int(time.time()) // 30
    for i in range(-window, window + 1):
        if hmac.compare_digest(_totp_at(secret_b32, step + i, len(code)), code):
            return True
    return False


def provisioning_uri(secret: str, email: str, *, issuer: str = "Chawa Smati") -> str:
    from urllib.parse import quote

    label = quote(f"{issuer}:{email}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&digits=6"
