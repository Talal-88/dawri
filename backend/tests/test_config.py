"""Tests for settings parsing."""

import pytest

from app.core.config import Settings


def test_cors_origins_are_split_from_a_comma_separated_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test, http://b.test")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_database_url_is_built_from_parts() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        postgres_user="u",
        postgres_password="p",
        postgres_host="db",
        postgres_port=5433,
        postgres_db="queue",
    )

    assert settings.database_url == "postgresql+asyncpg://u:p@db:5433/queue"
