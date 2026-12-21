"""Tests unitaires du worker de l'Outbox Notification."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.agents.notification.history_client import (
    HistoryClientError,
    LaravelHistoryClient,
)
from app.agents.notification.history_contracts import NotificationHistory
from app.agents.notification.keycloak_client import KeycloakAuthError
from app.agents.notification.outbox_contracts import (
    OutboxErrorCode,
    OutboxRecord,
    OutboxStatus,
)
from app.agents.notification.outbox_repository import (
    OutboxRepositoryError,
    PostgresOutboxRepository,
)
from app.agents.notification.outbox_worker import (
    OutboxWorker,
    WorkerOutcome,
)

# ============================================================
# FIXTURES
# ============================================================


@pytest.fixture
def record():
    """Construit un message Outbox réservé par un worker."""

    now = datetime.now(UTC)

    history = NotificationHistory.model_validate({
        "schema_version": "1.0",
        "id": str(uuid4()),
        "incident_id": str(uuid4()),
        "approval_id": None,
        "trace_id": str(uuid4()),
        "user_id": 12,
        "channel": "EMAIL",
        "recipient": "admin@exemple.local",
        "subject": "[HIGH] Incident détecté",
        "message": "Une anomalie a été détectée.",
        "status": "SENT",
        "attempts": 1,
        "error": None,
        "sent_at": now,
    })

    return OutboxRecord(
        id=history.id,
        payload=history,
        status=OutboxStatus.PROCESSING,
        attempts=1,
        created_at=now,
        available_at=now,
        updated_at=now,
        locked_until=now + timedelta(seconds=60),
        lock_token=uuid4(),
        last_error=None,
        last_http_status=None,
    )


@pytest.fixture
def repository(record):
    """Simule les opérations PostgreSQL."""

    repository = Mock(spec=PostgresOutboxRepository)

    repository.claim.return_value = record
    repository.acknowledge.return_value = True
    repository.schedule_retry.return_value = True
    repository.reject.return_value = True
    repository.block.return_value = True

    return repository


@pytest.fixture
def history_client():
    """Simule le client HTTP Laravel."""

    client = Mock(spec=LaravelHistoryClient)
    client.send_history = AsyncMock(return_value=201)

    return client


@pytest.fixture
def worker(repository, history_client):
    """Construit le worker avec ses dépendances simulées."""

    return OutboxWorker(
        repository,
        history_client,
        lease_seconds=60,
    )


# ============================================================
# 1. CONFIGURATION
# ============================================================


@pytest.mark.parametrize(
    "lease_seconds",
    [0, -1, 3601, True, False, 1.5, "60", None],
)
def test_invalid_lease_duration(
    repository,
    history_client,
    lease_seconds,
):
    with pytest.raises((TypeError, ValueError)):
        OutboxWorker(
            repository,
            history_client,
            lease_seconds=lease_seconds,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("lease_seconds", [1, 120, 3600])
async def test_custom_lease_duration(
    repository,
    history_client,
    lease_seconds,
):
    worker = OutboxWorker(
        repository,
        history_client,
        lease_seconds=lease_seconds,
    )

    await worker.run_once()

    repository.claim.assert_called_once_with(
        lease_seconds=lease_seconds,
    )


# ============================================================
# 2. OUTBOX VIDE
# ============================================================


@pytest.mark.asyncio
async def test_idle_when_outbox_is_empty(
    worker,
    repository,
    history_client,
):
    repository.claim.return_value = None

    result = await worker.run_once()

    assert result == WorkerOutcome.IDLE

    repository.claim.assert_called_once_with(
        lease_seconds=60,
    )

    history_client.send_history.assert_not_awaited()

    repository.acknowledge.assert_not_called()
    repository.schedule_retry.assert_not_called()
    repository.reject.assert_not_called()
    repository.block.assert_not_called()


# ============================================================
# 3. CONFIRMATION LARAVEL
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("http_status", [200, 201])
async def test_successful_delivery_is_acknowledged(
    worker,
    repository,
    history_client,
    record,
    http_status,
):
    history_client.send_history.return_value = http_status

    result = await worker.run_once()

    assert result == WorkerOutcome.ACKNOWLEDGED

    history_client.send_history.assert_awaited_once_with(
        record.payload,
    )

    repository.acknowledge.assert_called_once_with(
        record.id,
        record.lock_token,
        http_status=http_status,
    )

    repository.schedule_retry.assert_not_called()
    repository.reject.assert_not_called()
    repository.block.assert_not_called()


@pytest.mark.asyncio
async def test_original_payload_is_preserved(
    worker,
    history_client,
    record,
):
    original = record.payload.model_dump(mode="json")

    await worker.run_once()

    transmitted = history_client.send_history.await_args.args[0]

    assert transmitted.model_dump(mode="json") == original
    assert transmitted.id == record.id


# ============================================================
# 4. RETRY HTTP 5XX
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "http_status",
    [500, 502, 503, 504, 599],
)
async def test_backend_failure_schedules_retry(
    worker,
    repository,
    history_client,
    record,
    http_status,
):
    history_client.send_history.side_effect = HistoryClientError(
        "Backend indisponible.",
        retryable=True,
        status_code=http_status,
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.RETRY_SCHEDULED

    repository.schedule_retry.assert_called_once_with(
        record.id,
        record.lock_token,
        error_code=OutboxErrorCode.BACKEND_UNAVAILABLE,
        http_status=http_status,
    )

    repository.acknowledge.assert_not_called()
    repository.reject.assert_not_called()
    repository.block.assert_not_called()


# ============================================================
# 5. ERREURS RESEAU
# ============================================================


@pytest.mark.asyncio
async def test_network_failure_schedules_retry(
    worker,
    repository,
    history_client,
    record,
):
    history_client.send_history.side_effect = HistoryClientError(
        "Erreur réseau.",
        retryable=True,
        status_code=None,
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.RETRY_SCHEDULED

    repository.schedule_retry.assert_called_once_with(
        record.id,
        record.lock_token,
        error_code=OutboxErrorCode.NETWORK_ERROR,
    )

    repository.acknowledge.assert_not_called()
    repository.reject.assert_not_called()
    repository.block.assert_not_called()


# ============================================================
# 6. REJET DEFINITIF
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("http_status", "error_code"),
    [
        (409, OutboxErrorCode.IDEMPOTENCY_CONFLICT),
        (422, OutboxErrorCode.VALIDATION_ERROR),
    ],
)
async def test_permanent_failure_is_rejected(
    worker,
    repository,
    history_client,
    record,
    http_status,
    error_code,
):
    history_client.send_history.side_effect = HistoryClientError(
        "Message refusé.",
        retryable=False,
        status_code=http_status,
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.REJECTED

    repository.reject.assert_called_once_with(
        record.id,
        record.lock_token,
        error_code=error_code,
        http_status=http_status,
    )

    repository.acknowledge.assert_not_called()
    repository.schedule_retry.assert_not_called()
    repository.block.assert_not_called()


# ============================================================
# 7. BLOCAGE AUTHENTIFICATION
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("http_status", [401, 403, None])
async def test_authentication_failure_blocks_message(
    worker,
    repository,
    history_client,
    record,
    http_status,
):
    history_client.send_history.side_effect = HistoryClientError(
        "Authentification impossible.",
        retryable=False,
        status_code=http_status,
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.BLOCKED

    repository.block.assert_called_once_with(
        record.id,
        record.lock_token,
        error_code=OutboxErrorCode.AUTHENTICATION_ERROR,
        http_status=http_status,
    )

    repository.acknowledge.assert_not_called()
    repository.schedule_retry.assert_not_called()
    repository.reject.assert_not_called()


# ============================================================
# 8. ECHEC KEYCLOAK
# ============================================================


@pytest.mark.asyncio
async def test_keycloak_failure_blocks_message(
    worker,
    repository,
    history_client,
    record,
):
    history_client.send_history.side_effect = KeycloakAuthError(
        "Authentification Keycloak impossible.",
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.BLOCKED

    repository.block.assert_called_once_with(
        record.id,
        record.lock_token,
        error_code=OutboxErrorCode.AUTH_PROVIDER_ERROR,
    )

    repository.acknowledge.assert_not_called()
    repository.schedule_retry.assert_not_called()
    repository.reject.assert_not_called()


# ============================================================
# 9. REPONSES HTTP INATTENDUES
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "http_status",
    [202, 204, 301, 302, 400, 404, 405, 429],
)
async def test_unexpected_response_blocks_message(
    worker,
    repository,
    history_client,
    record,
    http_status,
):
    history_client.send_history.side_effect = HistoryClientError(
        "Réponse Laravel inattendue.",
        retryable=False,
        status_code=http_status,
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.BLOCKED

    repository.block.assert_called_once_with(
        record.id,
        record.lock_token,
        error_code=OutboxErrorCode.UNEXPECTED_RESPONSE,
        http_status=http_status,
    )

    repository.acknowledge.assert_not_called()
    repository.schedule_retry.assert_not_called()
    repository.reject.assert_not_called()


# ============================================================
# 10. PERTE DE RESERVATION
# ============================================================


@pytest.mark.asyncio
async def test_lost_lease_during_acknowledgement(
    worker,
    repository,
):
    repository.acknowledge.return_value = False

    result = await worker.run_once()

    assert result == WorkerOutcome.LEASE_LOST


@pytest.mark.asyncio
async def test_lost_lease_during_retry(
    worker,
    repository,
    history_client,
):
    repository.schedule_retry.return_value = False

    history_client.send_history.side_effect = HistoryClientError(
        "Backend indisponible.",
        retryable=True,
        status_code=503,
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.LEASE_LOST

    repository.acknowledge.assert_not_called()


@pytest.mark.asyncio
async def test_lost_lease_during_rejection(
    worker,
    repository,
    history_client,
):
    repository.reject.return_value = False

    history_client.send_history.side_effect = HistoryClientError(
        "Conflit.",
        retryable=False,
        status_code=409,
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.LEASE_LOST

    repository.acknowledge.assert_not_called()


@pytest.mark.asyncio
async def test_lost_lease_during_blocking(
    worker,
    repository,
    history_client,
):
    repository.block.return_value = False

    history_client.send_history.side_effect = HistoryClientError(
        "Authentification impossible.",
        retryable=False,
        status_code=401,
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.LEASE_LOST

    repository.acknowledge.assert_not_called()


@pytest.mark.asyncio
async def test_lost_lease_during_keycloak_failure(
    worker,
    repository,
    history_client,
):
    repository.block.return_value = False

    history_client.send_history.side_effect = KeycloakAuthError(
        "Keycloak indisponible.",
    )

    result = await worker.run_once()

    assert result == WorkerOutcome.LEASE_LOST

    repository.acknowledge.assert_not_called()


# ============================================================
# 11. ERREURS DE PERSISTANCE
# ============================================================


@pytest.mark.asyncio
async def test_claim_database_error_is_propagated(
    worker,
    repository,
    history_client,
):
    repository.claim.side_effect = OutboxRepositoryError(
        "PostgreSQL indisponible.",
    )

    with pytest.raises(OutboxRepositoryError):
        await worker.run_once()

    history_client.send_history.assert_not_awaited()

    repository.acknowledge.assert_not_called()


@pytest.mark.asyncio
async def test_acknowledgement_database_error_is_propagated(
    worker,
    repository,
):
    repository.acknowledge.side_effect = OutboxRepositoryError(
        "Confirmation impossible.",
    )

    with pytest.raises(OutboxRepositoryError):
        await worker.run_once()

    repository.schedule_retry.assert_not_called()
    repository.reject.assert_not_called()
    repository.block.assert_not_called()


@pytest.mark.asyncio
async def test_retry_database_error_is_propagated(
    worker,
    repository,
    history_client,
):
    history_client.send_history.side_effect = HistoryClientError(
        "Backend indisponible.",
        retryable=True,
        status_code=503,
    )

    repository.schedule_retry.side_effect = OutboxRepositoryError(
        "Planification impossible.",
    )

    with pytest.raises(OutboxRepositoryError):
        await worker.run_once()

    repository.acknowledge.assert_not_called()


@pytest.mark.asyncio
async def test_rejection_database_error_is_propagated(
    worker,
    repository,
    history_client,
):
    history_client.send_history.side_effect = HistoryClientError(
        "Conflit.",
        retryable=False,
        status_code=409,
    )

    repository.reject.side_effect = OutboxRepositoryError(
        "Rejet impossible.",
    )

    with pytest.raises(OutboxRepositoryError):
        await worker.run_once()

    repository.acknowledge.assert_not_called()


@pytest.mark.asyncio
async def test_block_database_error_is_propagated(
    worker,
    repository,
    history_client,
):
    history_client.send_history.side_effect = HistoryClientError(
        "Authentification impossible.",
        retryable=False,
        status_code=401,
    )

    repository.block.side_effect = OutboxRepositoryError(
        "Blocage impossible.",
    )

    with pytest.raises(OutboxRepositoryError):
        await worker.run_once()

    repository.acknowledge.assert_not_called()


# ============================================================
# 12. PROTECTION CONTRE LES ETATS INVALIDES
# ============================================================


@pytest.mark.asyncio
async def test_missing_lock_token_is_rejected(
    worker,
    repository,
    history_client,
    record,
):
    repository.claim.return_value = record.model_copy(
        update={"lock_token": None},
    )

    with pytest.raises(OutboxRepositoryError):
        await worker.run_once()

    history_client.send_history.assert_not_awaited()

    repository.acknowledge.assert_not_called()


@pytest.mark.asyncio
async def test_unexpected_exception_does_not_delete_message(
    worker,
    repository,
    history_client,
):
    history_client.send_history.side_effect = RuntimeError(
        "Erreur inattendue.",
    )

    with pytest.raises(RuntimeError):
        await worker.run_once()

    repository.acknowledge.assert_not_called()
    repository.schedule_retry.assert_not_called()
    repository.reject.assert_not_called()
    repository.block.assert_not_called()


# ============================================================
# 13. RUN_FOREVER : VALIDATION DES INTERVALLES
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "parameter",
    [
        "poll_interval_seconds",
        "error_delay_seconds",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        0,
        -1,
        3601,
        True,
        False,
        "1",
        None,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
async def test_run_forever_rejects_invalid_intervals(
    worker,
    repository,
    parameter,
    invalid_value,
):
    stop_event = asyncio.Event()

    with pytest.raises(ValueError, match=parameter):
        await worker.run_forever(
            stop_event,
            **{parameter: invalid_value},
        )

    repository.claim.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("interval", [0.001, 1, 3600])
async def test_run_forever_accepts_valid_intervals(
    worker,
    repository,
    interval,
):
    stop_event = asyncio.Event()
    stop_event.set()

    await worker.run_forever(
        stop_event,
        poll_interval_seconds=interval,
        error_delay_seconds=interval,
    )

    repository.claim.assert_not_called()


# ============================================================
# 14. RUN_FOREVER : ARRET AVANT DEMARRAGE
# ============================================================


@pytest.mark.asyncio
async def test_run_forever_stops_if_event_is_already_set(
    worker,
    repository,
    history_client,
):
    stop_event = asyncio.Event()
    stop_event.set()

    await asyncio.wait_for(
        worker.run_forever(stop_event),
        timeout=5,
    )

    repository.claim.assert_not_called()
    history_client.send_history.assert_not_awaited()


# ============================================================
# 15. RUN_FOREVER : TRAITEMENT CONTINU
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome",
    [
        WorkerOutcome.ACKNOWLEDGED,
        WorkerOutcome.RETRY_SCHEDULED,
        WorkerOutcome.REJECTED,
        WorkerOutcome.BLOCKED,
    ],
)
async def test_run_forever_processes_messages_without_waiting(
    worker,
    monkeypatch,
    outcome,
):
    stop_event = asyncio.Event()
    calls = 0

    async def run_iteration():
        nonlocal calls

        calls += 1

        if calls == 3:
            stop_event.set()

        return outcome

    run_once = AsyncMock(side_effect=run_iteration)
    wait_or_stop = AsyncMock()

    monkeypatch.setattr(
        worker,
        "run_once",
        run_once,
    )

    monkeypatch.setattr(
        worker,
        "_wait_or_stop",
        wait_or_stop,
    )

    await asyncio.wait_for(
        worker.run_forever(stop_event),
        timeout=5,
    )

    assert run_once.await_count == 3

    wait_or_stop.assert_not_awaited()


# ============================================================
# 16. RUN_FOREVER : ATTENTE SI OUTBOX VIDE
# ============================================================


@pytest.mark.asyncio
async def test_run_forever_waits_when_outbox_is_empty(
    worker,
    monkeypatch,
):
    stop_event = asyncio.Event()

    run_once = AsyncMock(
        return_value=WorkerOutcome.IDLE,
    )

    async def wait_then_stop(event, _delay):
        event.set()

    wait_or_stop = AsyncMock(
        side_effect=wait_then_stop,
    )

    monkeypatch.setattr(
        worker,
        "run_once",
        run_once,
    )

    monkeypatch.setattr(
        worker,
        "_wait_or_stop",
        wait_or_stop,
    )

    await asyncio.wait_for(
        worker.run_forever(
            stop_event,
            poll_interval_seconds=2.5,
        ),
        timeout=5,
    )

    run_once.assert_awaited_once()

    wait_or_stop.assert_awaited_once_with(
        stop_event,
        2.5,
    )


# ============================================================
# 17. RUN_FOREVER : ERREUR POSTGRESQL ET REPRISE
# ============================================================


@pytest.mark.asyncio
async def test_run_forever_recovers_after_database_error(
    worker,
    monkeypatch,
    caplog,
):
    stop_event = asyncio.Event()
    calls = 0

    error = OutboxRepositoryError(
        "Detail-interne-a-ne-pas-journaliser.",
    )

    async def run_iteration():
        nonlocal calls

        calls += 1

        if calls == 1:
            raise error

        stop_event.set()

        return WorkerOutcome.ACKNOWLEDGED

    run_once = AsyncMock(
        side_effect=run_iteration,
    )

    wait_or_stop = AsyncMock()

    monkeypatch.setattr(
        worker,
        "run_once",
        run_once,
    )

    monkeypatch.setattr(
        worker,
        "_wait_or_stop",
        wait_or_stop,
    )

    caplog.set_level(
        logging.INFO,
        logger="app.agents.notification.outbox_worker",
    )

    await asyncio.wait_for(
        worker.run_forever(
            stop_event,
            error_delay_seconds=5,
        ),
        timeout=5,
    )

    assert run_once.await_count == 2

    wait_or_stop.assert_awaited_once_with(
        stop_event,
        5,
    )

    assert (
        "Erreur de persistance Notification Outbox."
        in caplog.text
    )

    assert str(error) not in caplog.text

    assert "ACKNOWLEDGED" in caplog.text


# ============================================================
# 18. RUN_FOREVER : PERTE DE RESERVATION
# ============================================================


@pytest.mark.asyncio
async def test_run_forever_waits_after_lost_lease(
    worker,
    monkeypatch,
    caplog,
):
    stop_event = asyncio.Event()

    run_once = AsyncMock(
        return_value=WorkerOutcome.LEASE_LOST,
    )

    async def wait_then_stop(event, _delay):
        event.set()

    wait_or_stop = AsyncMock(
        side_effect=wait_then_stop,
    )

    monkeypatch.setattr(
        worker,
        "run_once",
        run_once,
    )

    monkeypatch.setattr(
        worker,
        "_wait_or_stop",
        wait_or_stop,
    )

    await asyncio.wait_for(
        worker.run_forever(
            stop_event,
            poll_interval_seconds=3,
        ),
        timeout=5,
    )

    run_once.assert_awaited_once()

    wait_or_stop.assert_awaited_once_with(
        stop_event,
        3,
    )

    assert (
        "Réservation Notification Outbox perdue."
        in caplog.text
    )


# ============================================================
# 19. RUN_FOREVER : ARRET PROPRE PENDANT UN ENVOI
# ============================================================


@pytest.mark.asyncio
async def test_run_forever_finishes_current_message_before_stop(
    worker,
    repository,
    history_client,
    record,
):
    stop_event = asyncio.Event()

    sending_started = asyncio.Event()
    allow_delivery = asyncio.Event()

    async def send_history(_payload):
        sending_started.set()

        await allow_delivery.wait()

        return 201

    history_client.send_history.side_effect = send_history

    task = asyncio.create_task(
        worker.run_forever(stop_event),
    )

    try:
        # Attendre le commencement de l'envoi Laravel.
        await asyncio.wait_for(
            sending_started.wait(),
            timeout=5,
        )

        # Demander l'arrêt pendant le traitement.
        stop_event.set()

        # Le message n'est pas encore confirmé.
        assert not task.done()

        repository.acknowledge.assert_not_called()

    finally:
        # Permettre au traitement de se terminer.
        stop_event.set()
        allow_delivery.set()

        await asyncio.wait_for(
            task,
            timeout=5,
        )

    repository.acknowledge.assert_called_once_with(
        record.id,
        record.lock_token,
        http_status=201,
    )

    # Aucun nouveau message ne doit être réservé.
    repository.claim.assert_called_once_with(
        lease_seconds=60,
    )

    history_client.send_history.assert_awaited_once_with(
        record.payload,
    )

    assert task.done()


# ============================================================
# 20. RUN_FOREVER : EXCEPTION INATTENDUE
# ============================================================


@pytest.mark.asyncio
async def test_run_forever_propagates_unexpected_exception(
    worker,
    monkeypatch,
    caplog,
):
    stop_event = asyncio.Event()

    run_once = AsyncMock(
        side_effect=RuntimeError(
            "Erreur inattendue.",
        ),
    )

    wait_or_stop = AsyncMock()

    monkeypatch.setattr(
        worker,
        "run_once",
        run_once,
    )

    monkeypatch.setattr(
        worker,
        "_wait_or_stop",
        wait_or_stop,
    )

    caplog.set_level(
        logging.INFO,
        logger="app.agents.notification.outbox_worker",
    )

    with pytest.raises(
        RuntimeError,
        match="Erreur inattendue",
    ):
        await asyncio.wait_for(
            worker.run_forever(stop_event),
            timeout=5,
        )

    run_once.assert_awaited_once()
    wait_or_stop.assert_not_awaited()

    assert (
        "Worker Notification Outbox arrêté."
        in caplog.text
    )


# ============================================================
# 21. RUN_FOREVER : ANNULATION ASYNCHRONE
# ============================================================


@pytest.mark.asyncio
async def test_run_forever_propagates_cancellation(
    worker,
    monkeypatch,
):
    stop_event = asyncio.Event()
    iteration_started = asyncio.Event()
    iteration_finished = asyncio.Event()

    async def run_iteration():
        iteration_started.set()

        await iteration_finished.wait()

        return WorkerOutcome.ACKNOWLEDGED

    run_once = AsyncMock(
        side_effect=run_iteration,
    )

    monkeypatch.setattr(
        worker,
        "run_once",
        run_once,
    )

    task = asyncio.create_task(
        worker.run_forever(stop_event),
    )

    try:
        await asyncio.wait_for(
            iteration_started.wait(),
            timeout=5,
        )

    finally:
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

    assert task.cancelled()


# ============================================================
# 22. WAIT_OR_STOP : EXPIRATION DU DELAI
# ============================================================


@pytest.mark.asyncio
async def test_wait_or_stop_returns_after_timeout(
    worker,
):
    stop_event = asyncio.Event()

    await asyncio.wait_for(
        worker._wait_or_stop(
            stop_event,
            0.001,
        ),
        timeout=5,
    )

    assert not stop_event.is_set()


# ============================================================
# 23. WAIT_OR_STOP : ARRET DEJA DEMANDE
# ============================================================


@pytest.mark.asyncio
async def test_wait_or_stop_returns_when_stop_is_already_set(
    worker,
):
    stop_event = asyncio.Event()
    stop_event.set()

    await asyncio.wait_for(
        worker._wait_or_stop(
            stop_event,
            3600,
        ),
        timeout=5,
    )

    assert stop_event.is_set()


# ============================================================
# 24. WAIT_OR_STOP : INTERRUPTION DE L'ATTENTE
# ============================================================


@pytest.mark.asyncio
async def test_wait_or_stop_is_interrupted_by_stop_event(
    worker,
):
    stop_event = asyncio.Event()

    task = asyncio.create_task(
        worker._wait_or_stop(
            stop_event,
            3600,
        ),
    )

    try:
        # Laisser la tâche entrer dans son attente.
        await asyncio.sleep(0)

        assert not task.done()

    finally:
        stop_event.set()

        await asyncio.wait_for(
            task,
            timeout=5,
        )

    assert task.done()
    assert stop_event.is_set()


# ============================================================
# 25. RUN_FOREVER : JOURNALISATION DU CYCLE DE VIE
# ============================================================


@pytest.mark.asyncio
async def test_run_forever_logs_start_and_stop(
    worker,
    caplog,
):
    stop_event = asyncio.Event()
    stop_event.set()

    caplog.set_level(
        logging.INFO,
        logger="app.agents.notification.outbox_worker",
    )

    await worker.run_forever(stop_event)

    assert (
        "Worker Notification Outbox démarré."
        in caplog.text
    )

    assert (
        "Worker Notification Outbox arrêté."
        in caplog.text
    )