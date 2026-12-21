"""Tests d'intégration PostgreSQL de la migration Outbox."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb

from app.agents.notification.history_contracts import NotificationHistory

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "app"
    / "agents"
    / "notification"
    / "migrations"
    / "001_create_notification_outbox.sql"
)


# =========================================================
# 1. Configuration de la base de test
# =========================================================


@pytest.fixture(scope="module")
def outbox_dsn():
    dsn = os.getenv("AGENT3_OUTBOX_TEST_DSN")

    if not dsn:
        pytest.skip("Base PostgreSQL de test non configurée.")

    config = conninfo_to_dict(dsn)

    # Protection contre l'utilisation d'une autre base.
    if (
        config.get("host") != "127.0.0.1"
        or config.get("port") != "55433"
        or config.get("dbname") != "agent3_outbox_test"
        or config.get("user") != "agent3_test"
    ):
        pytest.fail(
            "Ces tests exigent la base isolée de l'Agent 3."
        )

    return dsn


@pytest.fixture(scope="module")
def migration_ready(outbox_dsn):
    """Applique deux fois la migration pour vérifier sa réexécution."""

    migration = MIGRATION_PATH.read_text(
        encoding="utf-8-sig",
    )

    with psycopg.connect(
        outbox_dsn,
        connect_timeout=5,
    ) as connection:
        connection.execute(
            "CREATE SCHEMA IF NOT EXISTS agents"
        )

        connection.execute(migration, prepare=False)

        # Une seconde application ne doit pas échouer.
        connection.execute(migration, prepare=False)

    return outbox_dsn


@pytest.fixture
def db_connection(migration_ready):
    """Isole chaque test dans une transaction annulée."""

    with psycopg.connect(
        migration_ready,
        connect_timeout=5,
    ) as connection:
        try:
            yield connection
        finally:
            connection.rollback()


# =========================================================
# 2. Données et insertion de test
# =========================================================


@pytest.fixture
def row():
    now = datetime.now(UTC)

    history = NotificationHistory(
        id=uuid4(),
        incident_id=uuid4(),
        trace_id=str(uuid4()),
        user_id=12,
        channel="EMAIL",
        recipient="ahmed@exemple.local",
        subject="[HIGH] Incident détecté",
        message="Message de test PostgreSQL.",
        status="SENT",
        attempts=2,
        sent_at=now,
    )

    return {
        "id": history.id,
        "payload": history.model_dump(mode="json"),
        "status": "PENDING",
        "attempts": 0,
        "created_at": now,
        "available_at": now,
        "updated_at": now,
        "locked_until": None,
        "lock_token": None,
        "last_error": None,
        "last_http_status": None,
    }


def insert_row(connection, row):
    connection.execute(
        """
        INSERT INTO agents.notification_outbox (
            id,
            payload,
            status,
            attempts,
            created_at,
            available_at,
            updated_at,
            locked_until,
            lock_token,
            last_error,
            last_http_status
        )
        VALUES (
            %(id)s,
            %(payload)s,
            %(status)s,
            %(attempts)s,
            %(created_at)s,
            %(available_at)s,
            %(updated_at)s,
            %(locked_until)s,
            %(lock_token)s,
            %(last_error)s,
            %(last_http_status)s
        )
        """,
        {
            **row,
            "payload": Jsonb(row["payload"]),
        },
    )


# =========================================================
# 3. Migration et index
# =========================================================


def test_migration_creates_indexes(db_connection):
    results = db_connection.execute(
        """
        SELECT indexname
        FROM pg_indexes
        WHERE schemaname = 'agents'
          AND tablename = 'notification_outbox'
        """
    ).fetchall()

    indexes = {result[0] for result in results}

    assert "idx_notification_outbox_available" in indexes
    assert "idx_notification_outbox_expired_locks" in indexes


# =========================================================
# 4. Persistance du Message F
# =========================================================


def test_insert_and_read_message(db_connection, row):
    insert_row(db_connection, row)

    result = db_connection.execute(
        """
        SELECT status, attempts, payload
        FROM agents.notification_outbox
        WHERE id = %s
        """,
        (row["id"],),
    ).fetchone()

    assert result == (
        "PENDING",
        0,
        row["payload"],
    )


def test_duplicate_id_is_rejected(db_connection, row):
    insert_row(db_connection, row)

    with pytest.raises(psycopg.errors.UniqueViolation):
        insert_row(db_connection, row)


def test_payload_id_must_match_row_id(db_connection, row):
    row["payload"]["id"] = str(uuid4())

    with pytest.raises(psycopg.errors.CheckViolation):
        insert_row(db_connection, row)


# =========================================================
# 5. Validation réelle des contraintes SQL
# =========================================================


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "UNKNOWN"),
        ("attempts", -1),
        ("attempts", 1),
        ("payload", []),
        ("payload", {}),
        ("payload", {"id": None}),
        ("lock_token", uuid4()),
        ("last_error", "UNKNOWN_ERROR"),
        ("last_error", "NETWORK_ERROR"),
        ("last_http_status", 503),
        ("last_http_status", 600),
        ("status", "PROCESSING"),
        ("status", "RETRY"),
        ("status", "REJECTED"),
        ("status", "BLOCKED"),
    ],
)
def test_invalid_record_is_rejected(
    db_connection,
    row,
    field,
    value,
):
    row[field] = value

    with pytest.raises(psycopg.errors.CheckViolation):
        insert_row(db_connection, row)


def test_invalid_timestamp_order(db_connection, row):
    row["updated_at"] = (
        row["created_at"] - timedelta(seconds=1)
    )

    with pytest.raises(psycopg.errors.CheckViolation):
        insert_row(db_connection, row)


# =========================================================
# 6. Verrouillage
# =========================================================


def test_valid_processing_record(db_connection, row):
    lock_id = uuid4()

    row.update(
        status="PROCESSING",
        attempts=1,
        locked_until=(
            datetime.now(UTC) + timedelta(seconds=60)
        ),
        lock_token=lock_id,
    )

    insert_row(db_connection, row)

    result = db_connection.execute(
        """
        SELECT status, attempts, lock_token
        FROM agents.notification_outbox
        WHERE id = %s
        """,
        (row["id"],),
    ).fetchone()

    assert result == (
        "PROCESSING",
        1,
        lock_id,
    )


def test_processing_requires_complete_lock(
    db_connection,
    row,
):
    row.update(
        status="PROCESSING",
        attempts=1,
        lock_token=uuid4(),
        locked_until=None,
    )

    with pytest.raises(psycopg.errors.CheckViolation):
        insert_row(db_connection, row)


# =========================================================
# 7. États de retransmission et de rejet
# =========================================================


@pytest.mark.parametrize(
    ("status", "error_code", "http_status"),
    [
        ("RETRY", "BACKEND_UNAVAILABLE", 503),
        ("RETRY", "NETWORK_ERROR", None),
        ("REJECTED", "IDEMPOTENCY_CONFLICT", 409),
        ("REJECTED", "VALIDATION_ERROR", 422),
        ("BLOCKED", "AUTHENTICATION_ERROR", 401),
    ],
)
def test_valid_error_state(
    db_connection,
    row,
    status,
    error_code,
    http_status,
):
    row.update(
        status=status,
        attempts=1,
        last_error=error_code,
        last_http_status=http_status,
    )

    insert_row(db_connection, row)

    result = db_connection.execute(
        """
        SELECT status, last_error, last_http_status
        FROM agents.notification_outbox
        WHERE id = %s
        """,
        (row["id"],),
    ).fetchone()

    assert result == (
        status,
        error_code,
        http_status,
    )
