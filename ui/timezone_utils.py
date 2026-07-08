from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo


def _tz_name_from_auth(auth) -> str:
    profile = getattr(auth, "current_profile", None)
    name = str(getattr(profile, "timezone", "UTC") or "UTC").strip()
    return name or "UTC"


def tzinfo_from_auth(auth) -> ZoneInfo:
    name = _tz_name_from_auth(auth)
    try:
        return ZoneInfo(name)
    except Exception:
        return ZoneInfo("UTC")


def now_for_auth(auth) -> datetime:
    return datetime.now(tzinfo_from_auth(auth))


def format_now(auth, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return now_for_auth(auth).strftime(fmt)


def format_datetime_for_auth(dt: datetime | None, auth, fmt: str = "%Y-%m-%d %H:%M", default: str = "") -> str:
    if dt is None:
        return default
    tz = tzinfo_from_auth(auth)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz).strftime(fmt)
    return dt.astimezone(tz).strftime(fmt)


def timezone_label(auth) -> str:
    return _tz_name_from_auth(auth)
