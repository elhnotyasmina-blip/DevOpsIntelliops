"""Repository PostgreSQL de l'Inbox."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.contracts.event import Source
from app.inbox_outbox.database import get_connection
from app.inbox_outbox.models import (
    EnqueueResult,
    InboxRecord,
    InboxStatus,
)


def _enqueue_one(
    connection: Connection,
    *,
    source: Source,
    dedup_key: str,
    payload: dict[str, Any],
    secret_redacted: bool,
    received_at: datetime,
    max_attempts: int,
) -> EnqueueResult:
    """Insere un element dans une transaction existante."""

    if not dedup_key.strip() or len(dedup_key) > 256:
        raise ValueError("Invalid deduplication key")

    if max_attempts <= 0:
        raise ValueError("Invalid maximum attempts")

    if received_at.utcoffset() is None:
        raise ValueError("Reception timestamp must be timezone-aware")

    row = connection.execute(
        """
        INSERT INTO agents.inbox (
            id,
            source,
            dedup_key,
            payload,
            secret_redacted,
            trace_id,
            received_at,
            max_attempts
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (source, dedup_key)
        DO NOTHING
        RETURNING id, trace_id
        """,
        (
            uuid4(),
            source.value,
            dedup_key,
            Jsonb(payload),
            secret_redacted,
            uuid4(),
            received_at,
            max_attempts,
        ),
    ).fetchone()

    if row is not None:
        return EnqueueResult(
            id=row[0],
            trace_id=row[1],
            created=True,
        )

    existing = connection.execute(
        """
        SELECT id, trace_id
        FROM agents.inbox
        WHERE source = %s AND dedup_key = %s
        """,
        (source.value, dedup_key),
    ).fetchone()

    if existing is None:
        raise RuntimeError("Existing inbox record not found")

    return EnqueueResult(
        id=existing[0],
        trace_id=existing[1],
        created=False,
    )


def enqueue(
    *,
    source: Source,
    dedup_key: str,
    payload: dict[str, Any],
    secret_redacted: bool,
    received_at: datetime,
    max_attempts: int = 5,
) -> EnqueueResult:
    """Enregistre une livraison ou retrouve celle deja acceptee."""

    with get_connection() as connection:
        return _enqueue_one(
            connection,
            source=source,
            dedup_key=dedup_key,
            payload=payload,
            secret_redacted=secret_redacted,
            received_at=received_at,
            max_attempts=max_attempts,
        )


def enqueue_many(
    *,
    source: Source,
    items: Sequence[tuple[str, dict[str, Any]]],
    secret_redacted: bool,
    received_at: datetime,
    max_attempts: int = 5,
) -> list[EnqueueResult]:
    """Enregistre plusieurs elements dans une transaction atomique."""

    if not items:
        return []

    keys = [dedup_key for dedup_key, _ in items]

    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate keys within batch")

    results: dict[str, EnqueueResult] = {}

    with get_connection() as connection:
        for dedup_key, payload in sorted(
            items,
            key=lambda item: item[0],
        ):
            results[dedup_key] = _enqueue_one(
                connection,
                source=source,
                dedup_key=dedup_key,
                payload=payload,
                secret_redacted=secret_redacted,
                received_at=received_at,
                max_attempts=max_attempts,
            )

    return [results[key] for key in keys]


def claim_next(
    *,
    lease_seconds: int = 120,
) -> InboxRecord | None:
    """Reserve atomiquement la prochaine livraison disponible."""

    if lease_seconds <= 0:
        raise ValueError("Invalid lease duration")

    lock_token = uuid4()

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                WITH candidate AS (
                    SELECT id
                    FROM agents.inbox
                    WHERE status IN ('PENDING', 'RETRY')
                      AND available_at <= NOW()
                      AND attempts < max_attempts
                    ORDER BY available_at, received_at, id
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                )
                UPDATE agents.inbox AS inbox
                SET status = 'PROCESSING',
                    attempts = inbox.attempts + 1,
                    lock_token = %s,
                    locked_until = NOW()
                        + (%s * INTERVAL '1 second'),
                    updated_at = NOW()
                FROM candidate
                WHERE inbox.id = candidate.id
                RETURNING inbox.*
                """,
                (lock_token, lease_seconds),
            )

            row = cursor.fetchone()

            if row is None:
                return None

            row["source"] = Source(row["source"])
            row["status"] = InboxStatus(row["status"])

            record = InboxRecord(**row)

    return record


def mark_processed(
    *,
    inbox_id: UUID,
    lock_token: UUID,
) -> bool:
    """Confirme le traitement d'une livraison encore reservee."""

    with get_connection() as connection:
        result = connection.execute(
            """
            UPDATE agents.inbox
            SET status = 'PROCESSED',
                processed_at = NOW(),
                updated_at = NOW(),
                lock_token = NULL,
                locked_until = NULL,
                last_error = NULL
            WHERE id = %s
              AND status = 'PROCESSING'
              AND lock_token = %s
              AND locked_until > NOW()
            """,
            (inbox_id, lock_token),
        )

        updated = result.rowcount == 1

    return updated


def mark_failed(
    *,
    inbox_id: UUID,
    lock_token: UUID,
    error_code: str,
    retryable: bool = True,
    retry_delay_seconds: int = 10,
) -> bool:
    """Enregistre un echec temporaire ou definitif."""

    if retry_delay_seconds < 0:
        raise ValueError("Invalid retry delay")

    if (
        not error_code
        or len(error_code) > 100
        or not error_code.isascii()
        or not all(
            char.isalnum() or char == "_"
            for char in error_code
        )
    ):
        raise ValueError("Invalid error code")

    with get_connection() as connection:
        result = connection.execute(
            """
            UPDATE agents.inbox
            SET status = CASE
                    WHEN %s AND attempts < max_attempts
                    THEN 'RETRY'
                    ELSE 'DEAD'
                END,
                available_at = CASE
                    WHEN %s AND attempts < max_attempts
                    THEN NOW() + (%s * INTERVAL '1 second')
                    ELSE available_at
                END,
                last_error = %s,
                lock_token = NULL,
                locked_until = NULL,
                updated_at = NOW()
            WHERE id = %s
              AND status = 'PROCESSING'
              AND lock_token = %s
              AND locked_until > NOW()
            """,
            (
                retryable,
                retryable,
                retry_delay_seconds,
                error_code,
                inbox_id,
                lock_token,
            ),
        )

        updated = result.rowcount == 1

    return updated


def recover_expired() -> int:
    """Recover deliveries whose processing lease has expired."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE agents.inbox
                SET
                    status = CASE
                        WHEN attempts < max_attempts THEN 'RETRY'
                        ELSE 'DEAD'
                    END,
                    available_at = CASE
                        WHEN attempts < max_attempts THEN NOW()
                        ELSE available_at
                    END,
                    lock_token = NULL,
                    locked_until = NULL,
                    last_error = 'LEASE_EXPIRED',
                    updated_at = NOW()
                WHERE status = 'PROCESSING'
                  AND locked_until <= NOW()
                """
            )
            recovered = cursor.rowcount

    return recovered


def renew_lease(
    *,
    inbox_id: UUID,
    lock_token: UUID,
    lease_seconds: int = 120,
) -> bool:
    """Extend an active processing lease."""
    if lease_seconds <= 0:
        raise ValueError("Lease duration must be positive")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE agents.inbox
                SET
                    locked_until = NOW()
                        + (%s * INTERVAL '1 second'),
                    updated_at = NOW()
                WHERE id = %s
                  AND lock_token = %s
                  AND status = 'PROCESSING'
                  AND locked_until > NOW()
                """,
                (lease_seconds, inbox_id, lock_token),
            )
            updated = cursor.rowcount == 1

    return updated
