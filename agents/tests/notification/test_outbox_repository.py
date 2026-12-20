"""Tests du Repository PostgreSQL de l'Outbox Notification."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb

from app.agents.notification.history_contracts import NotificationHistory
from app.agents.notification.outbox_contracts import (
    OutboxConflictError,
    OutboxStatus,
)
from app.agents.notification.outbox_repository import (
    OutboxRepositoryError,
    PostgresOutboxRepository,
)

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "app"
    / "agents"
    / "notification"
    / "migrations"
    / "001_create_notification_outbox.sql"
)


# =========================================================
# 1. Configuration et données de test
# =========================================================


@pytest.fixture(scope="module")
def database_dsn():
    dsn = os.getenv("AGENT3_OUTBOX_TEST_DSN")

    if not dsn:
        pytest.skip("Base PostgreSQL de test non configurée.")

    config = conninfo_to_dict(dsn)

    if (
        config.get("host") != "127.0.0.1"
        or config.get("port") != "55433"
        or config.get("dbname") != "agent3_outbox_test"
        or config.get("user") != "agent3_test"
    ):
        pytest.fail(
            "Ces tests exigent la base isolée de l'Agent 3."
        )

    migration = MIGRATION_PATH.read_text(
        encoding="utf-8-sig",
    )

    with psycopg.connect(
        dsn,
        connect_timeout=5,
    ) as connection:
        connection.execute(
            "CREATE SCHEMA IF NOT EXISTS agents"
        )
        connection.execute(migration, prepare=False)

    return dsn


@pytest.fixture
def history():
    return NotificationHistory(
        id=uuid4(),
        incident_id=uuid4(),
        trace_id=str(uuid4()),
        user_id=12,
        channel="EMAIL",
        recipient="ahmed@exemple.local",
        subject="[HIGH] Incident détecté",
        message="Message F de test.",
        status="SENT",
        attempts=2,
        sent_at=datetime.now(UTC),
    )


@pytest.fixture
def repository(database_dsn, history):
    """Nettoie uniquement le message créé par chaque test."""

    repo = PostgresOutboxRepository(database_dsn)

    try:
        yield repo
    finally:
        with psycopg.connect(
            database_dsn,
            connect_timeout=5,
        ) as connection:
            connection.execute(
                """
                DELETE FROM agents.notification_outbox
                WHERE id = %s
                """,
                (history.id,),
            )


# =========================================================
# 2. Insertion et lecture réelles
# =========================================================


def test_enqueue_creates_record(repository, history):
    result = repository.enqueue(history)

    assert result.id == history.id
    assert result.created is True


def test_get_record_returns_saved_message(repository, history):
    repository.enqueue(history)

    record = repository.get_record(history.id)

    assert record is not None
    assert record.id == history.id
    assert record.payload == history
    assert record.status == OutboxStatus.PENDING
    assert record.attempts == 0
    assert record.payload.attempts == 2
    assert record.locked_until is None
    assert record.lock_token is None


def test_unknown_id_returns_none(repository):
    result = repository.get_record(uuid4())

    assert result is None


def test_message_survives_repository_recreation(
    repository,
    database_dsn,
    history,
):
    repository.enqueue(history)

    new_repository = PostgresOutboxRepository(
        database_dsn,
    )

    record = new_repository.get_record(history.id)

    assert record is not None
    assert record.payload == history


# =========================================================
# 3. Idempotence
# =========================================================


def test_enqueue_same_message_only_once(
    repository,
    database_dsn,
    history,
):
    first = repository.enqueue(history)
    second = repository.enqueue(history)

    assert first.created is True
    assert second.created is False
    assert first.id == second.id

    with psycopg.connect(database_dsn) as connection:
        result = connection.execute(
            """
            SELECT COUNT(*)
            FROM agents.notification_outbox
            WHERE id = %s
            """,
            (history.id,),
        ).fetchone()

    assert result == (1,)


def test_same_id_different_payload_is_rejected(
    repository,
    history,
):
    repository.enqueue(history)

    different = history.model_copy(
        update={"subject": "Sujet différent"},
    )

    with pytest.raises(OutboxConflictError):
        repository.enqueue(different)

    record = repository.get_record(history.id)

    assert record is not None
    assert record.payload == history


# =========================================================
# 4. Insertion concurrente
# =========================================================


def test_concurrent_enqueue_creates_one_record(
    repository,
    database_dsn,
    history,
):
    barrier = Barrier(4)

    def insert_message():
        barrier.wait(timeout=10)
        return repository.enqueue(history)

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(insert_message)
            for _ in range(4)
        ]

        results = [
            future.result(timeout=20)
            for future in futures
        ]

    assert sum(result.created for result in results) == 1

    assert all(
        result.id == history.id
        for result in results
    )

    with psycopg.connect(database_dsn) as connection:
        result = connection.execute(
            """
            SELECT COUNT(*)
            FROM agents.notification_outbox
            WHERE id = %s
            """,
            (history.id,),
        ).fetchone()

    assert result == (1,)


# =========================================================
# 5. Données persistées invalides
# =========================================================


def test_invalid_persisted_payload_is_rejected(
    repository,
    database_dsn,
    history,
):
    # Simule une ligne insérée sans passer par le Repository.
    # SQL valide son UUID, mais le Message F reste incomplet.
    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            INSERT INTO agents.notification_outbox (
                id,
                payload
            )
            VALUES (%s, %s)
            """,
            (
                history.id,
                Jsonb({"id": str(history.id)}),
            ),
        )

    with pytest.raises(
        OutboxRepositoryError,
        match="Enregistrement Outbox invalide",
    ):
        repository.get_record(history.id)


# =========================================================
# 6. Validation des paramètres
# =========================================================


def test_empty_dsn_is_rejected():
    with pytest.raises(ValueError):
        PostgresOutboxRepository("   ")


def test_invalid_history_is_rejected():
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(TypeError):
        repository.enqueue(None)


def test_invalid_message_id_is_rejected():
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(TypeError):
        repository.get_record("invalid-uuid")


# =========================================================
# 7. Gestion sécurisée des erreurs PostgreSQL
# =========================================================


@pytest.mark.parametrize(
    "operation",
    ["enqueue", "get_record"],
)
def test_database_error_is_sanitized(
    monkeypatch,
    history,
    operation,
):
    failed_connect = Mock(
        side_effect=psycopg.OperationalError(
            "PRIVATE_DATABASE_ERROR",
        )
    )

    monkeypatch.setattr(
        psycopg,
        "connect",
        failed_connect,
    )

    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(OutboxRepositoryError) as exc:
        if operation == "enqueue":
            repository.enqueue(history)
        else:
            repository.get_record(history.id)

    assert "PRIVATE_DATABASE_ERROR" not in str(exc.value)


# =========================================================
# 8. Gestion d'une suppression concurrente
# =========================================================


def test_enqueue_retries_when_conflicting_row_disappears(
    monkeypatch,
    history,
):
    connection = MagicMock()
    connection.__enter__.return_value = connection

    empty_cursor = Mock()
    empty_cursor.fetchone.return_value = None

    inserted_cursor = Mock()
    inserted_cursor.fetchone.return_value = {
        "id": history.id,
    }

    connection.execute.side_effect = [
        empty_cursor,
        empty_cursor,
        inserted_cursor,
    ]

    monkeypatch.setattr(
        psycopg,
        "connect",
        Mock(return_value=connection),
    )

    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    result = repository.enqueue(history)

    assert result.created is True
    assert result.id == history.id
    assert connection.execute.call_count == 3


def test_enqueue_fails_after_unresolved_conflicts(
    monkeypatch,
    history,
):
    connection = MagicMock()
    connection.__enter__.return_value = connection

    empty_cursor = Mock()
    empty_cursor.fetchone.return_value = None

    connection.execute.return_value = empty_cursor

    monkeypatch.setattr(
        psycopg,
        "connect",
        Mock(return_value=connection),
    )

    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(
        OutboxRepositoryError,
        match="Insertion concurrente non résolue",
    ):
        repository.enqueue(history)

    assert connection.execute.call_count == 6