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
    OutboxErrorCode,
    OutboxRecord,
    OutboxStatus,
)

MAX_RETRY_DELAY_SECONDS = 300


class OutboxRepositoryError(RuntimeError):
    """Erreur sécurisée de persistance de l'Outbox."""


def compute_outbox_retry_delay(attempts: int) -> int:
    """Calcule un délai exponentiel plafonné à 300 secondes."""

    if (
        not isinstance(attempts, int)
        or isinstance(attempts, bool)
        or attempts < 1
    ):
        raise ValueError(
            "Le nombre de tentatives doit être un entier positif."
        )

    delay = 1

    for _ in range(attempts - 1):
        delay = min(delay * 2, MAX_RETRY_DELAY_SECONDS)

        if delay == MAX_RETRY_DELAY_SECONDS:
            break

    return delay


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
                # confirmation Laravel. On retente alors l'insertion
                # avec exactement le même identifiant.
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

                    # Même identifiant et même contenu.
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

    # =====================================================
    # 5. Planification du retry
    # =====================================================

    def schedule_retry(
        self,
        message_id: UUID,
        lock_token: UUID,
        *,
        error_code: OutboxErrorCode,
        http_status: int | None = None,
    ) -> bool:
        """Planifie une retransmission après une erreur temporaire."""

        if not isinstance(message_id, UUID):
            raise TypeError(
                "L'identifiant du message doit être un UUID."
            )

        if not isinstance(lock_token, UUID):
            raise TypeError(
                "L'identifiant du verrou doit être un UUID."
            )

        if not isinstance(error_code, OutboxErrorCode):
            raise TypeError(
                "Le code d'erreur Outbox est invalide."
            )

        if error_code not in (
            OutboxErrorCode.BACKEND_UNAVAILABLE,
            OutboxErrorCode.NETWORK_ERROR,
        ):
            raise ValueError(
                "Seules les erreurs temporaires autorisent un retry."
            )

        if error_code == OutboxErrorCode.BACKEND_UNAVAILABLE:
            if (
                not isinstance(http_status, int)
                or isinstance(http_status, bool)
                or not 500 <= http_status <= 599
            ):
                raise ValueError(
                    "Une indisponibilité Laravel exige un statut HTTP 5xx."
                )

        if (
            error_code == OutboxErrorCode.NETWORK_ERROR
            and http_status is not None
        ):
            raise ValueError(
                "Une erreur réseau ne doit pas contenir de statut HTTP."
            )

        try:
            with psycopg.connect(
                self._dsn.get_secret_value(),
                connect_timeout=5,
                row_factory=dict_row,
            ) as connection:

                # Lecture du compteur directement en base.
                cursor = connection.execute(
                    """
                    SELECT attempts
                    FROM agents.notification_outbox
                    WHERE id = %s
                      AND status = 'PROCESSING'
                      AND lock_token = %s
                      AND locked_until > clock_timestamp()
                    FOR UPDATE
                    """,
                    (
                        message_id,
                        lock_token,
                    ),
                )

                row = cursor.fetchone()

                if row is None:
                    return False

                delay = compute_outbox_retry_delay(
                    row["attempts"],
                )

                # Planification sans modification du Message F.
                cursor = connection.execute(
                    """
                    UPDATE agents.notification_outbox
                    SET
                        status = 'RETRY',
                        available_at = statement_timestamp()
                            + (%s * INTERVAL '1 second'),
                        updated_at = statement_timestamp(),
                        locked_until = NULL,
                        lock_token = NULL,
                        last_error = %s,
                        last_http_status = %s
                    WHERE id = %s
                      AND status = 'PROCESSING'
                      AND lock_token = %s
                      AND locked_until > clock_timestamp()
                    RETURNING id
                    """,
                    (
                        delay,
                        error_code.value,
                        http_status,
                        message_id,
                        lock_token,
                    ),
                )

                updated = cursor.fetchone()

                return updated is not None

        except psycopg.Error:
            raise OutboxRepositoryError(
                "Impossible de planifier le retry Outbox."
            ) from None

    # =====================================================
    # 6. Rejet définitif du message
    # =====================================================

    def reject(
        self,
        message_id: UUID,
        lock_token: UUID,
        *,
        error_code: OutboxErrorCode,
        http_status: int,
    ) -> bool:
        """Conserve un message définitivement refusé par Laravel."""

        if not isinstance(error_code, OutboxErrorCode):
            raise TypeError(
                "Le code d'erreur Outbox est invalide."
            )

        if (
            not isinstance(http_status, int)
            or isinstance(http_status, bool)
        ):
            raise ValueError(
                "Le statut HTTP doit être un entier."
            )

        valid_rejection = (
            error_code == OutboxErrorCode.IDEMPOTENCY_CONFLICT
            and http_status == 409
        ) or (
            error_code == OutboxErrorCode.VALIDATION_ERROR
            and http_status == 422
        )

        if not valid_rejection:
            raise ValueError(
                "Seuls les rejets HTTP 409 et 422 sont autorisés "
                "avec leur code d'erreur correspondant."
            )

        return self._mark_terminal(
            message_id,
            lock_token,
            status=OutboxStatus.REJECTED,
            error_code=error_code,
            http_status=http_status,
        )

    # =====================================================
    # 7. Blocage pour intervention humaine
    # =====================================================

    def block(
        self,
        message_id: UUID,
        lock_token: UUID,
        *,
        error_code: OutboxErrorCode,
        http_status: int | None = None,
    ) -> bool:
        """Bloque un message nécessitant une intervention humaine."""

        if not isinstance(error_code, OutboxErrorCode):
            raise TypeError(
                "Le code d'erreur Outbox est invalide."
            )

        if http_status is not None and (
            not isinstance(http_status, int)
            or isinstance(http_status, bool)
            or not 100 <= http_status <= 599
        ):
            raise ValueError(
                "Le statut HTTP est invalide."
            )

        if error_code == OutboxErrorCode.AUTHENTICATION_ERROR:
            if http_status not in (None, 401, 403):
                raise ValueError(
                    "Une erreur d'authentification exige "
                    "un statut HTTP 401, 403 ou aucun statut."
                )

        elif error_code == OutboxErrorCode.AUTH_PROVIDER_ERROR:
            if http_status is not None:
                raise ValueError(
                    "Une erreur du fournisseur d'authentification "
                    "ne doit pas contenir de statut HTTP Laravel."
                )

        elif error_code == OutboxErrorCode.UNEXPECTED_RESPONSE:
            if (
                http_status is None
                or http_status in (200, 201, 401, 403, 409, 422)
                or 500 <= http_status <= 599
            ):
                raise ValueError(
                    "Le statut HTTP ne correspond pas "
                    "à une réponse Laravel inattendue."
                )

        else:
            raise ValueError(
                "Ce code d'erreur n'autorise pas "
                "le blocage du message."
            )

        return self._mark_terminal(
            message_id,
            lock_token,
            status=OutboxStatus.BLOCKED,
            error_code=error_code,
            http_status=http_status,
        )

    # =====================================================
    # 8. Transition vers un état non réessayable
    # =====================================================

    def _mark_terminal(
        self,
        message_id: UUID,
        lock_token: UUID,
        *,
        status: OutboxStatus,
        error_code: OutboxErrorCode,
        http_status: int | None,
    ) -> bool:
        """Enregistre un rejet ou un blocage sans supprimer le message."""

        if not isinstance(message_id, UUID):
            raise TypeError(
                "L'identifiant du message doit être un UUID."
            )

        if not isinstance(lock_token, UUID):
            raise TypeError(
                "L'identifiant du verrou doit être un UUID."
            )

        try:
            with psycopg.connect(
                self._dsn.get_secret_value(),
                connect_timeout=5,
                row_factory=dict_row,
            ) as connection:

                cursor = connection.execute(
                    """
                    UPDATE agents.notification_outbox
                    SET
                        status = %s,
                        updated_at = statement_timestamp(),
                        locked_until = NULL,
                        lock_token = NULL,
                        last_error = %s,
                        last_http_status = %s
                    WHERE id = %s
                      AND status = 'PROCESSING'
                      AND lock_token = %s
                      AND locked_until > clock_timestamp()
                    RETURNING id
                    """,
                    (
                        status.value,
                        error_code.value,
                        http_status,
                        message_id,
                        lock_token,
                    ),
                )

                updated = cursor.fetchone()

                return updated is not None

        except psycopg.Error:
            raise OutboxRepositoryError(
                "Impossible d'enregistrer le rejet "
                "ou le blocage du message Outbox."
            ) from None

    # =====================================================
    # 9. Supervision : comptage des messages en attente
    # =====================================================

    def count_pending(self) -> int:
        """Compte les messages dont le traitement reste à terminer."""

        try:
            with psycopg.connect(
                self._dsn.get_secret_value(),
                connect_timeout=5,
                row_factory=dict_row,
            ) as connection:

                connection.execute(
                    "SET LOCAL statement_timeout = '3s'"
                )

                cursor = connection.execute(
                    """
                    SELECT COUNT(*) AS pending_count
                    FROM agents.notification_outbox
                    WHERE status IN (
                        'PENDING',
                        'RETRY',
                        'PROCESSING'
                    )
                    """
                )

                row = cursor.fetchone()

                if row is None:
                    raise OutboxRepositoryError(
                        "Comptage Outbox indisponible."
                    )

                return int(row["pending_count"])

        except psycopg.Error:
            raise OutboxRepositoryError(
                "Impossible de compter les messages Outbox."
            ) from None
