"""Repository PostgreSQL de l'Outbox Notification."""

from uuid import UUID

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
