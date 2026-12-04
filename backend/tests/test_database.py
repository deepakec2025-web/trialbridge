import logging
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.database import create_database_engine
from app.main import initialize_database


@pytest.mark.parametrize(
    "configured_url, expected_driver",
    [
        (
            "postgres://trialbridge:password@localhost:5432/trialbridge",
            "postgresql+psycopg",
        ),
        (
            "postgresql://trialbridge:password@localhost:5432/trialbridge",
            "postgresql+psycopg",
        ),
        (
            "postgresql+psycopg://trialbridge:password@localhost:5432/trialbridge",
            "postgresql+psycopg",
        ),
    ],
)
def test_postgresql_urls_use_explicit_psycopg_driver(configured_url, expected_driver):
    settings = Settings(database_url=configured_url)
    engine = create_database_engine(settings)
    try:
        assert engine.url.drivername == expected_driver
        assert engine.pool._pre_ping is True
        assert engine.url.database == "trialbridge"
    finally:
        engine.dispose()


def test_sqlite_configuration_preserves_thread_safe_settings():
    settings = Settings(database_url="sqlite:///./test.db")
    engine = create_database_engine(settings)
    try:
        assert engine.url.drivername == "sqlite"
        assert engine.pool._pre_ping is True
    finally:
        engine.dispose()


def test_unsupported_database_scheme_has_non_secret_error():
    secret_url = "mysql://user:super-secret@localhost/database"
    with pytest.raises(ValueError, match="SQLite or PostgreSQL") as exc_info:
        create_database_engine(Settings(database_url=secret_url))
    assert "super-secret" not in str(exc_info.value)


def test_empty_database_url_has_non_secret_configuration_error():
    with pytest.raises(ValueError) as exc_info:
        Settings(database_url="")
    assert "DATABASE_URL is invalid" in str(exc_info.value)


def test_startup_database_failure_logs_safe_clear_message(
    monkeypatch, caplog
):
    password = "startup-super-secret"

    def fail_create_all(**kwargs):
        raise OperationalError(
            "SELECT 1",
            {},
            Exception(f"connection failed using password={password}"),
        )

    monkeypatch.setattr("app.main.Base.metadata.create_all", fail_create_all)
    with caplog.at_level(logging.ERROR):
        with pytest.raises(RuntimeError, match="Database initialization failed") as exc_info:
            initialize_database(Mock())

    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "Database initialization failed" in messages
    assert "DATABASE_URL" in messages
    assert password not in messages
    assert password not in str(exc_info.value)
