"""Tests du Repository PostgreSQL de l'Outbox Notification."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb

from app.agents.notification.history_contracts import NotificationHistory
from app.agents.notification.outbox_contracts import (
    OutboxConflictError,
    OutboxErrorCode,
    OutboxStatus,
)
from app.agents.notification.outbox_repository import (
    OutboxRepositoryError,
    PostgresOutboxRepository,
    compute_outbox_retry_delay,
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
def test_message_ids(history):
    """Identifiants des messages appartenant au test courant."""

    return [history.id]


@pytest.fixture
def repository(database_dsn, test_message_ids):
    """Nettoie uniquement les messages créés par le test."""

    repo = PostgresOutboxRepository(database_dsn)

    try:
        yield repo
    finally:
        with psycopg.connect(
            database_dsn,
            connect_timeout=5,
        ) as connection:
            for message_id in test_message_ids:
                connection.execute(
                    """
                    DELETE FROM agents.notification_outbox
                    WHERE id = %s
                    """,
                    (message_id,),
                )


@pytest.fixture
def claim_repository(repository, database_dsn):
    """Garantit une file de test vide avant les réservations."""

    with psycopg.connect(database_dsn) as connection:
        result = connection.execute(
            """
            SELECT COUNT(*)
            FROM agents.notification_outbox
            """
        ).fetchone()

    if result != (0,):
        pytest.fail(
            "L'Outbox de test doit être vide avant un test de claim."
        )

    return repository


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
    [
        "enqueue",
        "get_record",
        "claim",
        "acknowledge",
    ],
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

        elif operation == "get_record":
            repository.get_record(history.id)

        elif operation == "claim":
            repository.claim()

        else:
            repository.acknowledge(
                history.id,
                uuid4(),
                http_status=200,
            )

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


# =========================================================
# 9. Réservation d'un message
# =========================================================


def test_claim_empty_outbox(claim_repository):
    assert claim_repository.claim() is None


def test_claim_pending_message(claim_repository, history):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.id == history.id
    assert claimed.status == OutboxStatus.PROCESSING
    assert claimed.attempts == 1
    assert claimed.lock_token is not None
    assert claimed.locked_until is not None

    assert claimed.payload == history
    assert claimed.payload.attempts == 2

    assert claim_repository.get_record(history.id) == claimed


def test_claim_custom_lease_duration(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim(
        lease_seconds=120,
    )

    assert claimed is not None
    assert claimed.locked_until is not None

    assert (
        claimed.locked_until - claimed.updated_at
        == timedelta(seconds=120)
    )


def test_claim_does_not_reserve_active_lock(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    first = claim_repository.claim()

    assert first is not None

    second = claim_repository.claim()

    assert second is None

    stored = claim_repository.get_record(history.id)

    assert stored == first


# =========================================================
# 10. Récupération d'un verrou expiré
# =========================================================


def test_claim_recovers_expired_lock(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    first = claim_repository.claim()

    assert first is not None

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET locked_until = NOW() - INTERVAL '1 second'
            WHERE id = %s
            """,
            (history.id,),
        )

    recovered = claim_repository.claim()

    assert recovered is not None
    assert recovered.id == history.id

    assert recovered.status == OutboxStatus.PROCESSING
    assert recovered.attempts == 2
    assert recovered.lock_token != first.lock_token
    assert recovered.payload == first.payload
    assert recovered.locked_until is not None


# =========================================================
# 11. Gestion des messages en RETRY
# =========================================================


def test_claim_due_retry(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET
                status = 'RETRY',
                attempts = 1,
                last_error = 'BACKEND_UNAVAILABLE',
                last_http_status = 503,
                available_at = NOW() - INTERVAL '1 second'
            WHERE id = %s
            """,
            (history.id,),
        )

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.status == OutboxStatus.PROCESSING
    assert claimed.attempts == 2
    assert claimed.payload == history

    assert (
        claimed.last_error
        == OutboxErrorCode.BACKEND_UNAVAILABLE
    )
    assert claimed.last_http_status == 503


def test_claim_does_not_take_future_retry(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET
                status = 'RETRY',
                attempts = 1,
                last_error = 'NETWORK_ERROR',
                available_at = NOW() + INTERVAL '1 hour'
            WHERE id = %s
            """,
            (history.id,),
        )

    assert claim_repository.claim() is None

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status == OutboxStatus.RETRY
    assert record.attempts == 1


# =========================================================
# 12. Messages rejetés et bloqués
# =========================================================


@pytest.mark.parametrize(
    ("status", "error_code"),
    [
        ("REJECTED", "VALIDATION_ERROR"),
        ("BLOCKED", "AUTHENTICATION_ERROR"),
    ],
)
def test_claim_ignores_terminal_outbox_states(
    claim_repository,
    database_dsn,
    history,
    status,
    error_code,
):
    claim_repository.enqueue(history)

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET
                status = %s,
                attempts = 1,
                last_error = %s
            WHERE id = %s
            """,
            (
                status,
                error_code,
                history.id,
            ),
        )

    assert claim_repository.claim() is None

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status.value == status


# =========================================================
# 13. Ordre de réservation
# =========================================================


def test_claim_takes_oldest_available_message(
    claim_repository,
    database_dsn,
    history,
    test_message_ids,
):
    second_history = history.model_copy(
        update={"id": uuid4()},
    )

    test_message_ids.append(second_history.id)

    claim_repository.enqueue(history)
    claim_repository.enqueue(second_history)

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET available_at = NOW() - INTERVAL '1 hour'
            WHERE id = %s
            """,
            (second_history.id,),
        )

    first = claim_repository.claim()

    assert first is not None
    assert first.id == second_history.id

    second = claim_repository.claim()

    assert second is not None
    assert second.id == history.id


# =========================================================
# 14. Réservations concurrentes
# =========================================================


def test_concurrent_claim_only_one_worker(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    barrier = Barrier(4)

    def claim_message():
        barrier.wait(timeout=10)
        return claim_repository.claim()

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(claim_message)
            for _ in range(4)
        ]

        results = [
            future.result(timeout=20)
            for future in futures
        ]

    claimed = [
        result
        for result in results
        if result is not None
    ]

    assert len(claimed) == 1
    assert claimed[0].id == history.id
    assert claimed[0].attempts == 1


def test_concurrent_workers_claim_distinct_messages(
    claim_repository,
    history,
    test_message_ids,
):
    messages = [history]

    for _ in range(3):
        message = history.model_copy(
            update={"id": uuid4()},
        )

        messages.append(message)
        test_message_ids.append(message.id)

    for message in messages:
        claim_repository.enqueue(message)

    barrier = Barrier(4)

    def claim_message():
        barrier.wait(timeout=10)
        return claim_repository.claim()

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(claim_message)
            for _ in range(4)
        ]

        results = [
            future.result(timeout=20)
            for future in futures
        ]

    claimed = [
        result
        for result in results
        if result is not None
    ]

    assert len(claimed) == 4

    assert {
        record.id for record in claimed
    } == {
        message.id for message in messages
    }

    assert all(
        record.attempts == 1
        for record in claimed
    )

    assert len({
        record.lock_token
        for record in claimed
    }) == 4


# =========================================================
# 15. Vérification réelle de SKIP LOCKED
# =========================================================


def test_claim_skips_database_locked_row(
    claim_repository,
    database_dsn,
    history,
    test_message_ids,
):
    second_history = history.model_copy(
        update={"id": uuid4()},
    )

    test_message_ids.append(second_history.id)

    claim_repository.enqueue(history)
    claim_repository.enqueue(second_history)

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET available_at = NOW() - INTERVAL '1 hour'
            WHERE id = %s
            """,
            (history.id,),
        )

    timeout_dsn = make_conninfo(
        database_dsn,
        options="-c statement_timeout=3000",
    )

    second_repository = PostgresOutboxRepository(
        timeout_dsn,
    )

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            SELECT id
            FROM agents.notification_outbox
            WHERE id = %s
            FOR UPDATE
            """,
            (history.id,),
        ).fetchone()

        claimed = second_repository.claim()

        assert claimed is not None
        assert claimed.id == second_history.id


# =========================================================
# 16. Validation de la durée du verrou
# =========================================================


@pytest.mark.parametrize(
    "lease_seconds",
    [0, -1, 3601, True, 1.5, "60"],
)
def test_invalid_lease_duration(lease_seconds):
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(ValueError):
        repository.claim(
            lease_seconds=lease_seconds,
        )


# =========================================================
# 17. Annulation de réservation invalide
# =========================================================


def test_claim_invalid_payload_rolls_back(
    claim_repository,
    database_dsn,
    history,
):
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
        match="Message Outbox réservé invalide",
    ):
        claim_repository.claim()

    with psycopg.connect(database_dsn) as connection:
        result = connection.execute(
            """
            SELECT
                status,
                attempts,
                lock_token,
                locked_until
            FROM agents.notification_outbox
            WHERE id = %s
            """,
            (history.id,),
        ).fetchone()

    assert result == (
        "PENDING",
        0,
        None,
        None,
    )


# =========================================================
# 18. Confirmation réussie : HTTP 200 et 201
# =========================================================


@pytest.mark.parametrize("http_status", [200, 201])
def test_acknowledge_deletes_confirmed_message(
    claim_repository,
    history,
    http_status,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    result = claim_repository.acknowledge(
        claimed.id,
        claimed.lock_token,
        http_status=http_status,
    )

    assert result is True
    assert claim_repository.get_record(history.id) is None


def test_acknowledge_unknown_message_returns_false(
    claim_repository,
):
    result = claim_repository.acknowledge(
        uuid4(),
        uuid4(),
        http_status=200,
    )

    assert result is False


def test_repeated_acknowledge_returns_false(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    first = claim_repository.acknowledge(
        claimed.id,
        claimed.lock_token,
        http_status=201,
    )

    second = claim_repository.acknowledge(
        claimed.id,
        claimed.lock_token,
        http_status=200,
    )

    assert first is True
    assert second is False


# =========================================================
# 19. Protection contre les suppressions non autorisées
# =========================================================


def test_acknowledge_cannot_delete_pending_message(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    result = claim_repository.acknowledge(
        history.id,
        uuid4(),
        http_status=200,
    )

    assert result is False

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status == OutboxStatus.PENDING


def test_acknowledge_rejects_wrong_lock(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None

    result = claim_repository.acknowledge(
        history.id,
        uuid4(),
        http_status=200,
    )

    assert result is False
    assert claim_repository.get_record(history.id) == claimed


def test_acknowledge_rejects_expired_lock(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET locked_until = NOW() - INTERVAL '1 second'
            WHERE id = %s
            """,
            (history.id,),
        )

    result = claim_repository.acknowledge(
        claimed.id,
        claimed.lock_token,
        http_status=200,
    )

    assert result is False

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status == OutboxStatus.PROCESSING


def test_old_worker_cannot_delete_reclaimed_message(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    first = claim_repository.claim()

    assert first is not None
    assert first.lock_token is not None

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET locked_until = NOW() - INTERVAL '1 second'
            WHERE id = %s
            """,
            (history.id,),
        )

    second = claim_repository.claim()

    assert second is not None
    assert second.lock_token is not None
    assert second.lock_token != first.lock_token

    # L'ancien worker a perdu sa réservation.
    old_result = claim_repository.acknowledge(
        first.id,
        first.lock_token,
        http_status=200,
    )

    assert old_result is False

    assert claim_repository.get_record(history.id) == second

    # Le nouveau worker possède toujours le verrou.
    new_result = claim_repository.acknowledge(
        second.id,
        second.lock_token,
        http_status=200,
    )

    assert new_result is True
    assert claim_repository.get_record(history.id) is None


# =========================================================
# 20. Validation des codes HTTP de confirmation
# =========================================================


@pytest.mark.parametrize(
    "http_status",
    [
        204,
        400,
        401,
        403,
        409,
        422,
        500,
        503,
        200.0,
        "200",
        True,
    ],
)
def test_acknowledge_rejects_invalid_http_status(
    http_status,
):
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(ValueError):
        repository.acknowledge(
            uuid4(),
            uuid4(),
            http_status=http_status,
        )


def test_failed_response_preserves_message(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    with pytest.raises(ValueError):
        claim_repository.acknowledge(
            claimed.id,
            claimed.lock_token,
            http_status=503,
        )

    assert claim_repository.get_record(history.id) == claimed


# =========================================================
# 21. Validation des identifiants
# =========================================================


def test_acknowledge_rejects_invalid_message_id():
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(TypeError):
        repository.acknowledge(
            "invalid-uuid",
            uuid4(),
            http_status=200,
        )


def test_acknowledge_rejects_invalid_lock_token():
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(TypeError):
        repository.acknowledge(
            uuid4(),
            "invalid-uuid",
            http_status=200,
        )


# =========================================================
# 22. Confirmation concurrente
# =========================================================


def test_concurrent_acknowledge_deletes_only_once(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    barrier = Barrier(2)

    def confirm_message():
        barrier.wait(timeout=10)

        return claim_repository.acknowledge(
            claimed.id,
            claimed.lock_token,
            http_status=200,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(confirm_message)
            for _ in range(2)
        ]

        results = [
            future.result(timeout=20)
            for future in futures
        ]

    assert results.count(True) == 1
    assert results.count(False) == 1

    assert claim_repository.get_record(history.id) is None


# =========================================================
# 23. Calcul du backoff exponentiel
# =========================================================


@pytest.mark.parametrize(
    ("attempts", "expected"),
    [
        (1, 1),
        (2, 2),
        (3, 4),
        (4, 8),
        (5, 16),
        (6, 32),
        (7, 64),
        (8, 128),
        (9, 256),
        (10, 300),
        (11, 300),
        (1000, 300),
    ],
)
def test_outbox_retry_delay(attempts, expected):
    result = compute_outbox_retry_delay(attempts)

    assert result == expected


@pytest.mark.parametrize("attempts", [0, -1])
def test_outbox_retry_delay_rejects_invalid_attempts(attempts):
    with pytest.raises(ValueError):
        compute_outbox_retry_delay(attempts)


# =========================================================
# 24. Planification d'un retry
# =========================================================


def test_schedule_retry_after_backend_failure(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    result = claim_repository.schedule_retry(
        claimed.id,
        claimed.lock_token,
        error_code=OutboxErrorCode.BACKEND_UNAVAILABLE,
        http_status=503,
    )

    assert result is True

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.id == history.id
    assert record.status == OutboxStatus.RETRY
    assert record.attempts == 1

    assert record.locked_until is None
    assert record.lock_token is None

    assert (
        record.last_error
        == OutboxErrorCode.BACKEND_UNAVAILABLE
    )

    assert record.last_http_status == 503
    assert record.payload == history

    assert (
        record.available_at - record.updated_at
        == timedelta(seconds=1)
    )


def test_schedule_retry_after_network_failure(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    result = claim_repository.schedule_retry(
        claimed.id,
        claimed.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert result is True

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status == OutboxStatus.RETRY
    assert record.last_error == OutboxErrorCode.NETWORK_ERROR
    assert record.last_http_status is None
    assert record.payload == history


# =========================================================
# 25. Backoff réel dans PostgreSQL
# =========================================================


def test_retry_backoff_increases_between_claims(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    for attempt, expected_delay in [
        (1, 1),
        (2, 2),
        (3, 4),
    ]:
        claimed = claim_repository.claim()

        assert claimed is not None
        assert claimed.lock_token is not None
        assert claimed.attempts == attempt

        result = claim_repository.schedule_retry(
            claimed.id,
            claimed.lock_token,
            error_code=OutboxErrorCode.BACKEND_UNAVAILABLE,
            http_status=503,
        )

        assert result is True

        record = claim_repository.get_record(history.id)

        assert record is not None
        assert record.status == OutboxStatus.RETRY
        assert record.attempts == attempt

        assert (
            record.available_at - record.updated_at
            == timedelta(seconds=expected_delay)
        )

        assert record.payload == history
        assert record.payload.attempts == 2

        # Simule l'écoulement du délai, sans attendre réellement.
        with psycopg.connect(database_dsn) as connection:
            connection.execute(
                """
                UPDATE agents.notification_outbox
                SET available_at = NOW() - INTERVAL '1 second'
                WHERE id = %s
                """,
                (history.id,),
            )


def test_retry_backoff_is_capped_at_300_seconds(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    # Simule un message ayant déjà été réservé plusieurs fois.
    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET attempts = 100
            WHERE id = %s
            """,
            (history.id,),
        )

    result = claim_repository.schedule_retry(
        claimed.id,
        claimed.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert result is True

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.attempts == 100

    assert (
        record.available_at - record.updated_at
        == timedelta(seconds=300)
    )

    # Le message reste disponible pour un futur traitement.
    assert record.status == OutboxStatus.RETRY
    assert record.payload == history


# =========================================================
# 26. Respect du délai de retransmission
# =========================================================


def test_scheduled_retry_is_not_claimed_before_due_time(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    # Utilise un grand compteur afin d'obtenir le délai maximal.
    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET attempts = 10
            WHERE id = %s
            """,
            (history.id,),
        )

    assert claim_repository.schedule_retry(
        claimed.id,
        claimed.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    ) is True

    assert claim_repository.claim() is None

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status == OutboxStatus.RETRY


# =========================================================
# 27. Protection contre les verrous invalides
# =========================================================


def test_schedule_retry_unknown_message(
    claim_repository,
):
    result = claim_repository.schedule_retry(
        uuid4(),
        uuid4(),
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert result is False


def test_schedule_retry_rejects_pending_record(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    result = claim_repository.schedule_retry(
        history.id,
        uuid4(),
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert result is False

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status == OutboxStatus.PENDING
    assert record.attempts == 0


def test_schedule_retry_rejects_wrong_lock(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None

    result = claim_repository.schedule_retry(
        claimed.id,
        uuid4(),
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert result is False

    assert claim_repository.get_record(history.id) == claimed


def test_schedule_retry_rejects_expired_lock(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET locked_until = NOW() - INTERVAL '1 second'
            WHERE id = %s
            """,
            (history.id,),
        )

    result = claim_repository.schedule_retry(
        claimed.id,
        claimed.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert result is False

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status == OutboxStatus.PROCESSING
    assert record.attempts == 1


def test_old_worker_cannot_schedule_retry(
    claim_repository,
    database_dsn,
    history,
):
    claim_repository.enqueue(history)

    first = claim_repository.claim()

    assert first is not None
    assert first.lock_token is not None

    with psycopg.connect(database_dsn) as connection:
        connection.execute(
            """
            UPDATE agents.notification_outbox
            SET locked_until = NOW() - INTERVAL '1 second'
            WHERE id = %s
            """,
            (history.id,),
        )

    second = claim_repository.claim()

    assert second is not None
    assert second.lock_token is not None
    assert second.lock_token != first.lock_token

    result = claim_repository.schedule_retry(
        first.id,
        first.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert result is False

    assert claim_repository.get_record(history.id) == second

    assert claim_repository.schedule_retry(
        second.id,
        second.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    ) is True


def test_repeated_schedule_retry_is_rejected(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    first = claim_repository.schedule_retry(
        claimed.id,
        claimed.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    saved = claim_repository.get_record(history.id)

    second = claim_repository.schedule_retry(
        claimed.id,
        claimed.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert first is True
    assert second is False

    assert claim_repository.get_record(history.id) == saved


# =========================================================
# 28. Validation des codes d'erreur
# =========================================================


@pytest.mark.parametrize(
    "error_code",
    [
        OutboxErrorCode.AUTHENTICATION_ERROR,
        OutboxErrorCode.IDEMPOTENCY_CONFLICT,
        OutboxErrorCode.VALIDATION_ERROR,
        OutboxErrorCode.UNEXPECTED_RESPONSE,
        OutboxErrorCode.AUTH_PROVIDER_ERROR,
    ],
)
def test_schedule_retry_rejects_permanent_errors(error_code):
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(ValueError):
        repository.schedule_retry(
            uuid4(),
            uuid4(),
            error_code=error_code,
        )


@pytest.mark.parametrize(
    "http_status",
    [
        None,
        200,
        401,
        403,
        409,
        422,
        499,
        600,
        True,
        500.0,
        "503",
    ],
)
def test_backend_failure_requires_5xx(http_status):
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(ValueError):
        repository.schedule_retry(
            uuid4(),
            uuid4(),
            error_code=OutboxErrorCode.BACKEND_UNAVAILABLE,
            http_status=http_status,
        )


def test_network_error_cannot_have_http_status():
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(ValueError):
        repository.schedule_retry(
            uuid4(),
            uuid4(),
            error_code=OutboxErrorCode.NETWORK_ERROR,
            http_status=503,
        )


def test_schedule_retry_rejects_invalid_error_type():
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(TypeError):
        repository.schedule_retry(
            uuid4(),
            uuid4(),
            error_code="NETWORK_ERROR",
        )


# =========================================================
# 29. Validation des identifiants
# =========================================================


def test_schedule_retry_rejects_invalid_message_id():
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(TypeError):
        repository.schedule_retry(
            "invalid-uuid",
            uuid4(),
            error_code=OutboxErrorCode.NETWORK_ERROR,
        )


def test_schedule_retry_rejects_invalid_lock_token():
    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(TypeError):
        repository.schedule_retry(
            uuid4(),
            "invalid-uuid",
            error_code=OutboxErrorCode.NETWORK_ERROR,
        )


# =========================================================
# 30. Planification concurrente
# =========================================================


def test_concurrent_schedule_retry_only_once(
    claim_repository,
    history,
):
    claim_repository.enqueue(history)

    claimed = claim_repository.claim()

    assert claimed is not None
    assert claimed.lock_token is not None

    barrier = Barrier(2)

    def retry_message():
        barrier.wait(timeout=10)

        return claim_repository.schedule_retry(
            claimed.id,
            claimed.lock_token,
            error_code=OutboxErrorCode.NETWORK_ERROR,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(retry_message)
            for _ in range(2)
        ]

        results = [
            future.result(timeout=20)
            for future in futures
        ]

    assert results.count(True) == 1
    assert results.count(False) == 1

    record = claim_repository.get_record(history.id)

    assert record is not None
    assert record.status == OutboxStatus.RETRY
    assert record.attempts == 1


# =========================================================
# 31. Gestion des erreurs PostgreSQL
# =========================================================


def test_schedule_retry_database_error_is_sanitized(
    monkeypatch,
):
    monkeypatch.setattr(
        psycopg,
        "connect",
        Mock(
            side_effect=psycopg.OperationalError(
                "PRIVATE_DATABASE_ERROR",
            )
        ),
    )

    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    with pytest.raises(OutboxRepositoryError) as exc:
        repository.schedule_retry(
            uuid4(),
            uuid4(),
            error_code=OutboxErrorCode.NETWORK_ERROR,
        )

    assert "PRIVATE_DATABASE_ERROR" not in str(exc.value)


def test_schedule_retry_returns_false_if_lock_expires_during_update(
    monkeypatch,
):
    connection = MagicMock()
    connection.__enter__.return_value = connection

    selected_cursor = Mock()
    selected_cursor.fetchone.return_value = {
        "attempts": 1,
    }

    updated_cursor = Mock()
    updated_cursor.fetchone.return_value = None

    connection.execute.side_effect = [
        selected_cursor,
        updated_cursor,
    ]

    monkeypatch.setattr(
        psycopg,
        "connect",
        Mock(return_value=connection),
    )

    repository = PostgresOutboxRepository(
        "postgresql://127.0.0.1/unused",
    )

    result = repository.schedule_retry(
        uuid4(),
        uuid4(),
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    assert result is False
    assert connection.execute.call_count == 2
