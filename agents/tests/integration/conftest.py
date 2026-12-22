"""Configuration des tests d'integration PostgreSQL."""

import os
from collections.abc import Iterator

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from app.config import settings
from app.migrations.migrate import run_migrations

TEST_DATABASE_NAME = "intelliops_agent1_test"


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Recupere et valide la configuration de test."""

    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("TEST_DATABASE_URL not configured")

    parameters = conninfo_to_dict(database_url)

    if parameters.get("dbname") != TEST_DATABASE_NAME:
        pytest.fail("Integration tests require the dedicated test database")

    if parameters.get("user") != "agents":
        pytest.fail("Integration tests require the agents role")

    with psycopg.connect(
        database_url,
        connect_timeout=5,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT current_database(), current_user"
            )

            identity = cursor.fetchone()

            if identity != (TEST_DATABASE_NAME, "agents"):
                pytest.fail("Unexpected PostgreSQL identity")

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(
            settings,
            "database_url",
            database_url,
        )

        run_migrations()

    return database_url


@pytest.fixture(autouse=True)
def isolated_inbox(
    test_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    """Isole les donnees de chaque test."""

    monkeypatch.setattr(
        settings,
        "database_url",
        test_database_url,
    )

    def clean_inbox() -> None:
        with psycopg.connect(
            test_database_url,
            connect_timeout=5,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("TRUNCATE TABLE agents.inbox")

    clean_inbox()

    try:
        yield
    finally:
        clean_inbox()
