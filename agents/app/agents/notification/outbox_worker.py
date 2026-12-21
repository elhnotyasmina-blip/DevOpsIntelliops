"""Worker asynchrone de transmission des messages F."""

import asyncio
from enum import StrEnum
from uuid import UUID

from app.agents.notification.history_client import (
    HistoryClientError,
    LaravelHistoryClient,
)
from app.agents.notification.keycloak_client import KeycloakAuthError
from app.agents.notification.outbox_contracts import OutboxErrorCode
from app.agents.notification.outbox_repository import (
    OutboxRepositoryError,
    PostgresOutboxRepository,
)


class WorkerOutcome(StrEnum):
    """Résultat du traitement d'un message Outbox."""

    IDLE = "IDLE"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RETRY_SCHEDULED = "RETRY_SCHEDULED"
    REJECTED = "REJECTED"
    BLOCKED = "BLOCKED"
    LEASE_LOST = "LEASE_LOST"


class OutboxWorker:
    """Transmet les messages F persistés vers Laravel."""

    def __init__(
        self,
        repository: PostgresOutboxRepository,
        history_client: LaravelHistoryClient,
        *,
        lease_seconds: int = 60,
    ) -> None:
        if (
            not isinstance(lease_seconds, int)
            or isinstance(lease_seconds, bool)
            or not 1 <= lease_seconds <= 3600
        ):
            raise ValueError(
                "La durée du verrou doit être entre "
                "1 et 3600 secondes."
            )

        self._repository = repository
        self._history_client = history_client
        self._lease_seconds = lease_seconds

    async def run_once(self) -> WorkerOutcome:
        """Réserve et traite un seul message disponible."""

        record = await asyncio.to_thread(
            self._repository.claim,
            lease_seconds=self._lease_seconds,
        )

        if record is None:
            return WorkerOutcome.IDLE

        lock_token = record.lock_token

        if lock_token is None:
            raise OutboxRepositoryError(
                "Le message réservé ne possède pas de verrou."
            )

        try:
            http_status = await self._history_client.send_history(
                record.payload,
            )

        except KeycloakAuthError:
            updated = await asyncio.to_thread(
                self._repository.block,
                record.id,
                lock_token,
                error_code=OutboxErrorCode.AUTH_PROVIDER_ERROR,
            )

            return self._outcome(
                updated,
                WorkerOutcome.BLOCKED,
            )

        except HistoryClientError as error:
            return await self._handle_history_error(
                record.id,
                lock_token,
                error,
            )

        acknowledged = await asyncio.to_thread(
            self._repository.acknowledge,
            record.id,
            lock_token,
            http_status=http_status,
        )

        return self._outcome(
            acknowledged,
            WorkerOutcome.ACKNOWLEDGED,
        )

    async def _handle_history_error(
        self,
        message_id: UUID,
        lock_token: UUID,
        error: HistoryClientError,
    ) -> WorkerOutcome:
        """Applique la transition adaptée à l'erreur Laravel."""

        status_code = error.status_code

        # Erreur réseau ou timeout.
        if status_code is None and error.retryable:
            updated = await asyncio.to_thread(
                self._repository.schedule_retry,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.NETWORK_ERROR,
            )

            outcome = WorkerOutcome.RETRY_SCHEDULED

        # Indisponibilité temporaire du backend.
        elif status_code is not None and 500 <= status_code <= 599:
            updated = await asyncio.to_thread(
                self._repository.schedule_retry,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.BACKEND_UNAVAILABLE,
                http_status=status_code,
            )

            outcome = WorkerOutcome.RETRY_SCHEDULED

        # Conflit d'idempotence.
        elif status_code == 409:
            updated = await asyncio.to_thread(
                self._repository.reject,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.IDEMPOTENCY_CONFLICT,
                http_status=409,
            )

            outcome = WorkerOutcome.REJECTED

        # Message refusé par Laravel.
        elif status_code == 422:
            updated = await asyncio.to_thread(
                self._repository.reject,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.VALIDATION_ERROR,
                http_status=422,
            )

            outcome = WorkerOutcome.REJECTED

        # Authentification refusée ou token invalide.
        elif status_code in (None, 401, 403):
            updated = await asyncio.to_thread(
                self._repository.block,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.AUTHENTICATION_ERROR,
                http_status=status_code,
            )

            outcome = WorkerOutcome.BLOCKED

        # Réponse HTTP non prévue par le contrat.
        else:
            updated = await asyncio.to_thread(
                self._repository.block,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.UNEXPECTED_RESPONSE,
                http_status=status_code,
            )

            outcome = WorkerOutcome.BLOCKED

        return self._outcome(updated, outcome)

    @staticmethod
    def _outcome(
        updated: bool,
        success: WorkerOutcome,
    ) -> WorkerOutcome:
        """Signale la perte éventuelle de la réservation."""

        if not updated:
            return WorkerOutcome.LEASE_LOST

        return success
