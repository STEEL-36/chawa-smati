"""Application settings (Pydantic Settings)."""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_JWT_EXACT = {
    "change-me",
    "change-me-in-production",
    "changeme",
    "secret",
    "password",
    "biztrack",
    "dev-only",
    "placeholder",
    "jwt_secret",
}

_WEAK_JWT_PREFIXES = (
    "change-me",
    "changeme",
    "dev-only",
    "placeholder",
)


def _is_weak_jwt_secret(value: str) -> bool:
    v = (value or "").strip()
    if len(v) < 32:
        return True
    low = v.lower()
    if low in _WEAK_JWT_EXACT:
        return True
    return any(low.startswith(p) for p in _WEAK_JWT_PREFIXES)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Chawa Smati API"
    api_v1_prefix: str = "/api/v1"
    environment: str = os.getenv("BIZTRACK_ENV", "development")
    debug: bool = environment not in {"prod", "production"}

    database_url: str = os.getenv(
        "DATABASE_URL",
        "sqlite:///zenith.db" if os.path.exists("zenith.db") else "sqlite:///biztrack.db",
    )

    jwt_secret: str = os.getenv("JWT_SECRET", os.getenv("SECRET_KEY", "change-me-in-production"))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    refresh_token_expire_days: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "14"))

    cors_origins: str = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_production_secrets(self) -> None:
        """Refuse weak JWT material when running as production."""
        if self.environment not in {"prod", "production"}:
            return
        if _is_weak_jwt_secret(self.jwt_secret):
            raise RuntimeError(
                "JWT_SECRET is missing or too weak for production "
                "(require 32+ random characters; do not use change-me / biztrack placeholders)."
            )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_production_secrets()
    return settings
