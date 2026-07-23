"""Human-readable transfer token generation and normalization."""

from __future__ import annotations

import re
import secrets

_TOKEN_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_TOKEN_RE = re.compile(r"^TRF-[A-Z0-9]{4}-[A-Z0-9]{4}$")


def generate_transfer_token() -> str:
    """Return unique token like TRF-7KX9-PQ42."""
    part1 = "".join(secrets.choice(_TOKEN_CHARS) for _ in range(4))
    part2 = "".join(secrets.choice(_TOKEN_CHARS) for _ in range(4))
    return f"TRF-{part1}-{part2}"


def normalize_transfer_token(raw: str) -> str:
    token = (raw or "").strip().upper().replace(" ", "")
    if not _TOKEN_RE.match(token):
        raise ValueError("Invalid transfer token format. Example: TRF-7KX9-PQ42")
    return token
