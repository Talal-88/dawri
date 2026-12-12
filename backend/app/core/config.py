"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app import __version__


class Settings(BaseSettings):
    """All configuration comes from the environment or a local .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Dawri"
    app_version: str = __version__
    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    postgres_user: str = "dawri"
    postgres_password: str = "dawri"  # noqa: S105 - development default only
    postgres_db: str = "dawri"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = Field(default="dev-only-secret-change-me-0123456789abcdef", min_length=32)
    jwt_expire_minutes: int = 480

    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # Public address of the web app, used in QR codes (for example https://queue.example.com).
    public_app_url: str = "http://localhost:8080"

    # Web Push (VAPID). Generate a pair with scripts/generate_vapid_keys.py; empty turns push off.
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@example.com"
    # Push endpoints must be on one of these hosts (or a subdomain), so a client cannot make the
    # server send requests to any address it likes (SSRF).
    push_allowed_hosts: Annotated[list[str], NoDecode] = [
        "fcm.googleapis.com",
        "push.services.mozilla.com",
        "notify.windows.com",
        "push.apple.com",
    ]

    # Joins allowed per client IP address per window (protects the queue from spam).
    join_rate_limit: int = 10
    join_rate_window_seconds: int = 60

    # Passwords for the demo accounts created by scripts/seed.py (development only).
    seed_admin_password: str = Field(default="DawriAdmin-2026", min_length=8)
    seed_staff_password: str = Field(default="DawriStaff-2026", min_length=8)

    @field_validator("cors_origins", "push_allowed_hosts", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def push_enabled(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
