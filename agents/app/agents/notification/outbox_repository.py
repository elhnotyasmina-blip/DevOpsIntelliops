"""Repository PostgreSQL de l'Outbox Notification."""

from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import SecretStr, ValidationError

from app.agents.notification.history_contracts import NotificationHistory
from app.agents.notification.outbox_contracts import (
    OutboxConflictError,
    OutboxEnqueueResult,
    OutboxRecord,
)


class OutboxRepositoryError(RuntimeError):
    """Erreur sécurisée de persistance de l'Outbox."""


class PostgresOutboxRepository:
    """Gère la persistance des messages F dans PostgreSQL."""

    def __init__(self, dsn: str) -> None:
        if not dsn.strip():
            raise ValueError(
                "La connexion PostgreSQL est obligatoire."
            )

        self._dsn = SecretStr(dsn)

    # =====================================================
    # 1. Insertion durable et idempotente
    # =====================================================

    def enqueue(
        self,
        history: NotificationHistory,
    ) -> OutboxEnqueueResult:
        """Enregistre un message F de manière idempotente."""

        if not isinstance(history, NotificationHistory):
            raise TypeError(
                "Un objet NotificationHistory est obligatoire."
            )

        payload = history.model_dump(mode="json")

        try:
            with psycopg.connect(
                self._dsn.get_secret_value(),
                connect_timeout=5,
                row_factory=dict_row,
            ) as connection:

                # Un message concurrent peut être supprimé après
                # confirmation Laravel. Dans ce cas, on retente
                # l'insertion avec exactement le même identifiant.
                for _ in range(3):
                    cursor = connection.execute(
                        """
                        INSERT INTO agents.notification_outbox (
                            id,
                            payload
                        )
                        VALUES (%s, %s)
                        ON CONFLICT (id) DO NOTHING
                        RETURNING id
                        """,
                        (
                            history.id,
                            Jsonb(payload),
                        ),
                    )

                    inserted = cursor.fetchone()

                    if inserted is not None:
                        return OutboxEnqueueResult(
                            id=history.id,
                            created=True,
                        )

                    cursor = connection.execute(
                        """
                        SELECT payload = %s AS same_payload
                        FROM agents.notification_outbox
                        WHERE id = %s
                        FOR UPDATE
                        """,
                        (
                            Jsonb(payload),
                            history.id,
                        ),
                    )

                    existing = cursor.fetchone()

                    if existing is None:
                        continue

                    # Même identifiant et même contenu :
                    # l'enregistrement existe déjà.
                    if existing["same_payload"]:
                        return OutboxEnqueueResult(
                            id=history.id,
                            created=False,
                        )

                    # Même identifiant mais contenu différent.
                    raise OutboxConflictError(
                        "Conflit d'idempotence dans l'Outbox."
                    )

                raise OutboxRepositoryError(
                    "Insertion concurrente non résolue. "
                    "Réessayer avec le même identifiant."
                )

        except psycopg.Error:
            raise OutboxRepositoryError(
                "Impossible de persister le message dans l'Outbox."
            ) from None

    # =====================================================
    # 2. Lecture d'un message
    # =====================================================

    def get_record(
        self,
        message_id: UUID,
    ) -> OutboxRecord | None:
        """Récupère un message Outbox par son identifiant."""

        if not isinstance(message_id, UUID):
            raise TypeError(
                "L'identifiant doit être un UUID."
            )

        try:
            with psycopg.connect(
                self._dsn.get_secret_value(),
                connect_timeout=5,
                row_factory=dict_row,
            ) as connection:

                cursor = connection.execute(
                    """
                    SELECT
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
                    FROM agents.notification_outbox
                    WHERE id = %s
                    """,
                    (message_id,),
                )

                row = cursor.fetchone()

                if row is None:
                    return None

                return OutboxRecord.model_validate(row)

        except ValidationError:
            raise OutboxRepositoryError(
                "Enregistrement Outbox invalide."
            ) from None

        except psycopg.Error:
            raise OutboxRepositoryError(
                "Impossible de consulter l'Outbox."
            ) from None

    # =====================================================
    # 3. Réservation concurrente
    # =====================================================

    def claim(
        self,
        *,
        lease_seconds: int = 60,
    ) -> OutboxRecord | None:
        """Réserve un message disponible pour un worker."""

        if (
            not isinstance(lease_seconds, int)
            or isinstance(lease_seconds, bool)
            or not 1 <= lease_seconds <= 3600
        ):
            raise ValueError(
                "La durée du verrou doit être entre 1 et 3600 secondes."
            )

        lock_token = uuid4()

        try:
            with psycopg.connect(
                self._dsn.get_secret_value(),
                connect_timeout=5,
                row_factory=dict_row,
            ) as connection:

                cursor = connection.execute(
                    """
                    WITH candidate AS (
                        SELECT id
                        FROM agents.notification_outbox
                        WHERE (
                            status IN ('PENDING', 'RETRY')
                            AND available_at <= NOW()
                        )
                        OR (
                            status = 'PROCESSING'
                            AND locked_until <= NOW()
                        )
                        ORDER BY
                            CASE
                                WHEN status = 'PROCESSING'
                                THEN locked_until
                                ELSE available_at
                            END,
                            created_at,
                            id
                        LIMIT 1
                        FOR UPDATE SKIP LOCKED
                    )
                    UPDATE agents.notification_outbox AS outbox
                    SET
                        status = 'PROCESSING',
                        attempts = outbox.attempts + 1,
                        locked_until = NOW()
                            + (%s * INTERVAL '1 second'),
                        lock_token = %s,
                        updated_at = NOW()
                    FROM candidate
                    WHERE outbox.id = candidate.id
                    RETURNING
                        outbox.id,
                        outbox.payload,
                        outbox.status,
                        outbox.attempts,
                        outbox.created_at,
                        outbox.available_at,
                        outbox.updated_at,
                        outbox.locked_until,
                        outbox.lock_token,
                        outbox.last_error,
                        outbox.last_http_status
                    """,
                    (
                        lease_seconds,
                        lock_token,
                    ),
                )

                row = cursor.fetchone()

                if row is None:
                    return None

                return OutboxRecord.model_validate(row)

        except ValidationError:
            raise OutboxRepositoryError(
                "Message Outbox réservé invalide."
            ) from None

        except psycopg.Error:
            raise OutboxRepositoryError(
                "Impossible de réserver un message Outbox."
            ) from None

    # =====================================================
    # 4. Confirmation de réception par Laravel
    # =====================================================

    def acknowledge(
        self,
        message_id: UUID,
        lock_token: UUID,
        *,
        http_status: int,
    ) -> bool:
        """Supprime un message confirmé par Laravel."""

        if not isinstance(message_id, UUID):
            raise TypeError(
                "L'identifiant du message doit être un UUID."
            )

        if not isinstance(lock_token, UUID):
            raise TypeError(
                "L'identifiant du verrou doit être un UUID."
            )

        if (
            not isinstance(http_status, int)
            or isinstance(http_status, bool)
            or http_status not in (200, 201)
        ):
            raise ValueError(
                "Seuls les statuts HTTP 200 et 201 "
                "autorisent la suppression du message."
            )

        try:
            with psycopg.connect(
                self._dsn.get_secret_value(),
                connect_timeout=5,
                row_factory=dict_row,
            ) as connection:

                cursor = connection.execute(
                    """
                    DELETE FROM agents.notification_outbox
                    WHERE id = %s
                      AND status = 'PROCESSING'
                      AND lock_token = %s
                      AND locked_until > clock_timestamp()
                    RETURNING id
                    """,
                    (
                        message_id,
                        lock_token,
                    ),
                )

                deleted = cursor.fetchone()

                return deleted is not None

        except psycopg.Error:
            raise OutboxRepositoryError(
                "Impossible de confirmer le message Outbox."
            ) from None
