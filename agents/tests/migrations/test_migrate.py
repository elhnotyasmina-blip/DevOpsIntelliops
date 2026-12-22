"""Tests du gestionnaire commun de migrations PostgreSQL."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from app.config import settings
from app.migrations.migrate import (
    discover_migrations,
    main,
    run_migrations,
)

TEST_DATABASE = "intelliops_migrations_test"


@pytest.fixture
def migration_database(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[str]:
    """Prepare exclusivement la base dediee aux migrations."""

    url = os.getenv("MIGRATIONS_TEST_DATABASE_URL")

    if not url:
        pytest.skip("Migration test database not configured")

    parameters = conninfo_to_dict(url)

    if (
        parameters.get("dbname") != TEST_DATABASE
        or parameters.get("user") != "agents"
    ):
        pytest.fail("Dedicated migration test database required")

    with psycopg.connect(url, connect_timeout=5) as connection:
        identity = connection.execute(
            "SELECT current_database(), current_user"
        ).fetchone()

        if identity != (TEST_DATABASE, "agents"):
            pytest.fail("Unexpected PostgreSQL identity")

    monkeypatch.setattr(settings, "database_url", url)

    def reset_schema() -> None:
        with psycopg.connect(url, connect_timeout=5) as connection:
            connection.execute(
                "DROP SCHEMA IF EXISTS agents CASCADE"
            )
            connection.execute(
                "CREATE SCHEMA agents"
            )

    reset_schema()

    try:
        yield url
    finally:
        reset_schema()


def test_discover_migrations_in_order(tmp_path: Path) -> None:
    (tmp_path / "002_second.sql").touch()
    (tmp_path / "001_first.sql").touch()

    migrations = discover_migrations(tmp_path)

    assert [path.name for path in migrations] == [
        "001_first.sql",
        "002_second.sql",
    ]


def test_empty_directory_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="No SQL migrations"):
        discover_migrations(tmp_path)


def test_invalid_filename_rejected(tmp_path: Path) -> None:
    (tmp_path / "invalid.sql").touch()

    with pytest.raises(ValueError, match="Invalid migration filename"):
        discover_migrations(tmp_path)


def test_duplicate_version_rejected(tmp_path: Path) -> None:
    (tmp_path / "001_first.sql").touch()
    (tmp_path / "001_second.sql").touch()

    with pytest.raises(ValueError, match="Duplicate migration version"):
        discover_migrations(tmp_path)


def test_installation_on_empty_database(
    migration_database: str,
) -> None:
    assert run_migrations() == 2

    with psycopg.connect(migration_database) as connection:
        tables = connection.execute(
            """
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'agents'
            """
        ).fetchall()

        history = connection.execute(
            """
            SELECT version, filename
            FROM agents.schema_migrations
            ORDER BY version
            """
        ).fetchall()

    assert {row[0] for row in tables} == {
        "inbox",
        "notification_outbox",
        "schema_migrations",
    }

    assert history == [
        ("001", "001_create_inbox.sql"),
        ("002", "002_create_notification_outbox.sql"),
    ]


def test_second_execution_does_not_reapply(
    migration_database: str,
) -> None:
    assert run_migrations() == 2

    with psycopg.connect(migration_database) as connection:
        before = connection.execute(
            """
            SELECT version, applied_at
            FROM agents.schema_migrations
            ORDER BY version
            """
        ).fetchall()

    assert run_migrations() == 0

    with psycopg.connect(migration_database) as connection:
        after = connection.execute(
            """
            SELECT version, applied_at
            FROM agents.schema_migrations
            ORDER BY version
            """
        ).fetchall()

    assert after == before


def test_failed_migration_is_rolled_back(
    migration_database: str,
    tmp_path: Path,
) -> None:
    (tmp_path / "001_valid.sql").write_text(
        "CREATE TABLE agents.valid_table (id INTEGER);",
        encoding="utf-8",
    )

    (tmp_path / "002_invalid.sql").write_text(
        """
        CREATE TABLE agents.failed_table (id INTEGER);
        SELECT * FROM agents.nonexistent_table;
        """,
        encoding="utf-8",
    )

    with pytest.raises(psycopg.Error):
        run_migrations(tmp_path)

    with psycopg.connect(migration_database) as connection:
        history = connection.execute(
            """
            SELECT version
            FROM agents.schema_migrations
            ORDER BY version
            """
        ).fetchall()

        tables = connection.execute(
            """
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'agents'
            """
        ).fetchall()

    assert history == [("001",)]
    assert ("valid_table",) in tables
    assert ("failed_table",) not in tables


def test_existing_data_is_preserved(
    migration_database: str,
    tmp_path: Path,
) -> None:
    (tmp_path / "001_create_table.sql").write_text(
        "CREATE TABLE agents.sample (id INTEGER PRIMARY KEY);",
        encoding="utf-8",
    )

    assert run_migrations(tmp_path) == 1

    with psycopg.connect(migration_database) as connection:
        connection.execute(
            "INSERT INTO agents.sample (id) VALUES (42)"
        )

    (tmp_path / "002_add_column.sql").write_text(
        "ALTER TABLE agents.sample ADD COLUMN label TEXT;",
        encoding="utf-8",
    )

    assert run_migrations(tmp_path) == 1

    with psycopg.connect(migration_database) as connection:
        rows = connection.execute(
            "SELECT id, label FROM agents.sample"
        ).fetchall()

    assert rows == [(42, None)]
    assert run_migrations(tmp_path) == 0


def test_concurrent_executions(
    migration_database: str,
) -> None:
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(run_migrations)
        second = executor.submit(run_migrations)

        results = [
            first.result(timeout=30),
            second.result(timeout=30),
        ]

    assert sorted(results) == [0, 2]

    with psycopg.connect(migration_database) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM agents.schema_migrations"
        ).fetchone()

    assert count == (2,)


def test_main_returns_nonzero_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail() -> int:
        raise RuntimeError("Simulated migration failure")

    monkeypatch.setattr(
        "app.migrations.migrate.run_migrations",
        fail,
    )

    assert main() == 1
