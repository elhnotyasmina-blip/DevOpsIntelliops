"""Worker asynchrone de l'Outbox Notification."""

import asyncio
import logging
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

logger = logging.getLogger(__name__)


class WorkerOutcome(StrEnum):
    """Résultats possibles d'une itération du worker."""

    IDLE = "IDLE"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RETRY_SCHEDULED = "RETRY_SCHEDULED"
    REJECTED = "REJECTED"
    BLOCKED = "BLOCKED"
    LEASE_LOST = "LEASE_LOST"


class OutboxWorker:
    """Transmet les messages persistés dans l'Outbox à Laravel."""

    def __init__(
        self,
        repository: PostgresOutboxRepository,
        history_client: LaravelHistoryClient,
        *,
        lease_seconds: int = 60,
    ) -> None:
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, int)
            or not 1 <= lease_seconds <= 3600
        ):
            raise ValueError(
                "La durée de réservation doit être comprise "
                "entre 1 et 3600 secondes."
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
        """Classe les erreurs Laravel et applique la transition adaptée."""

        status_code = error.status_code

        # Erreur réseau sans réponse HTTP.
        if status_code is None and error.retryable:
            updated = await asyncio.to_thread(
                self._repository.schedule_retry,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.NETWORK_ERROR,
            )

            outcome = WorkerOutcome.RETRY_SCHEDULED

        # Indisponibilité temporaire de Laravel.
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

        # Message F invalide.
        elif status_code == 422:
            updated = await asyncio.to_thread(
                self._repository.reject,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.VALIDATION_ERROR,
                http_status=422,
            )

            outcome = WorkerOutcome.REJECTED

        # Erreur d'authentification ou d'autorisation.
        elif status_code in (None, 401, 403):
            updated = await asyncio.to_thread(
                self._repository.block,
                message_id,
                lock_token,
                error_code=OutboxErrorCode.AUTHENTICATION_ERROR,
                http_status=status_code,
            )

            outcome = WorkerOutcome.BLOCKED

        # Toute autre réponse non prévue par le contrat.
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
        """Détecte une réservation perdue pendant le traitement."""

        if not updated:
            return WorkerOutcome.LEASE_LOST

        return success

    async def run_forever(
        self,
        stop_event: asyncio.Event,
        *,
        poll_interval_seconds: float = 1.0,
        error_delay_seconds: float = 5.0,
    ) -> None:
        """Traite continuellement l'Outbox jusqu'à une demande d'arrêt.

        Lorsqu'un message est disponible, le worker le traite
        sans attendre inutilement.

        Lorsque l'Outbox est vide, une attente asynchrone
        évite les interrogations excessives de PostgreSQL.

        En cas d'erreur PostgreSQL, le worker attend avant
        de tenter une nouvelle réservation.

        Une demande d'arrêt laisse l'itération en cours
        se terminer avant de quitter la boucle.
        """

        self._validate_interval(
            poll_interval_seconds,
            "poll_interval_seconds",
        )

        self._validate_interval(
            error_delay_seconds,
            "error_delay_seconds",
        )

        logger.info("Worker Notification Outbox démarré.")

        try:
            while not stop_event.is_set():
                try:
                    outcome = await self.run_once()

                except OutboxRepositoryError:
                    # Ne jamais journaliser le DSN, le payload
                    # ou les détails bruts de l'exception.
                    logger.warning(
                        "Erreur de persistance Notification Outbox."
                    )

                    await self._wait_or_stop(
                        stop_event,
                        error_delay_seconds,
                    )

                    continue

                if outcome == WorkerOutcome.IDLE:
                    await self._wait_or_stop(
                        stop_event,
                        poll_interval_seconds,
                    )

                elif outcome == WorkerOutcome.LEASE_LOST:
                    logger.warning(
                        "Réservation Notification Outbox perdue."
                    )

                    await self._wait_or_stop(
                        stop_event,
                        poll_interval_seconds,
                    )

                else:
                    # Seul le résultat technique est journalisé.
                    # Aucun destinataire, message ou jeton.
                    logger.info(
                        "Notification Outbox : %s",
                        outcome.value,
                    )

        finally:
            logger.info("Worker Notification Outbox arrêté.")

    @staticmethod
    def _validate_interval(
        value: float,
        name: str,
    ) -> None:
        """Valide une durée d'attente comprise entre 0 et 3600 s."""

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 < value <= 3600
        ):
            raise ValueError(
                f"{name} doit être strictement positif "
                "et inférieur ou égal à 3600 secondes."
            )

    @staticmethod
    async def _wait_or_stop(
        stop_event: asyncio.Event,
        delay_seconds: float,
    ) -> None:
        """Attend un délai ou se termine dès la demande d'arrêt."""

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=delay_seconds,
            )

        except TimeoutError:
            # Le délai est écoulé : une nouvelle itération
            # peut commencer.
            pass