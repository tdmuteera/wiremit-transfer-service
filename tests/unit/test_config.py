"""Settings defaults, env overrides and password redaction in repr."""

from __future__ import annotations  # postpone annotation evaluation

import os  # temporary env overrides

import pytest  # markers

from app.config import Settings


@pytest.mark.unit
def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """from_env uses the documented local defaults when env is empty."""

    for key in (
        "DB_HOST",
        "DB_PORT",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD",
        "TEST_DB_NAME",
        "LOG_LEVEL",
        "DB_CONNECT_TIMEOUT_SECONDS",
        "DB_POOL_MIN_SIZE",
        "DB_POOL_MAX_SIZE",
    ):
        monkeypatch.delenv(key, raising=False)
    settings = Settings.from_env()
    assert settings.db_host == "localhost"
    assert settings.db_port == 5433
    assert settings.db_name == "wiremit"
    assert settings.test_db_name == "wiremit_test"
    assert settings.db_connect_timeout_seconds == 2


@pytest.mark.unit
def test_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environment variables override defaults."""

    monkeypatch.setenv("DB_HOST", "db.example")
    monkeypatch.setenv("DB_PORT", "5555")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    settings = Settings.from_env()
    assert settings.db_host == "db.example"
    assert settings.db_port == 5555
    assert settings.log_level == "DEBUG"


@pytest.mark.unit
def test_settings_repr_hides_password(monkeypatch: pytest.MonkeyPatch) -> None:
    """repr(settings) must not include the database password."""

    monkeypatch.setenv("DB_PASSWORD", "super_secret_password_value")
    settings = Settings.from_env()
    text = repr(settings)
    assert "super_secret_password_value" not in text
    assert "db_password" not in text or "..." in text or "db_password" in text and "super_secret" not in text
    # field(repr=False) omits the value entirely from the generated repr.
    assert "super_secret_password_value" not in text
    _ = os.environ  # keep import used for clarity in comments above
