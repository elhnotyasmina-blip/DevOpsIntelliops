"""Repository PostgreSQL de l'Inbox."""

from datetime import datetime
from typing import Any
from uuid import uuid4

from psycopg.types.json import Jsonb

from app.contracts.event import Source
from app.inbox_outbox.database import get_connection
from app.inbox_outbox.models import EnqueueResult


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

    if not dedup_key.strip() or len(dedup_key) > 256:
        raise ValueError("Invalid deduplication key")

    if max_attempts <= 0:
        raise ValueError("Invalid maximum attempts")

    if received_at.utcoffset() is None:
        raise ValueError("Reception timestamp must be timezone-aware")

    reception_id = uuid4()
    trace_id = uuid4()

    with get_connection() as connection:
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
                reception_id,
                source.value,
                dedup_key,
                Jsonb(payload),
                secret_redacted,
                trace_id,
                received_at,
                max_attempts,
            ),
        ).fetchone()

        if row is not None:
            result = EnqueueResult(
                id=row[0],
                trace_id=row[1],
                created=True,
            )
        else:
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

            result = EnqueueResult(
                id=existing[0],
                trace_id=existing[1],
                created=False,
            )

    return result
