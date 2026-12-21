"""Tests d'intégration PostgreSQL et HTTP de l'Outbox Notification."""

import asyncio
import json
import os
from collections import deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app.agents.notification.history_client import LaravelHistoryClient
from app.agents.notification.history_contracts import NotificationHistory
from app.agents.notification.keycloak_client import (
    KeycloakAuthError,
    KeycloakTokenProvider,
)
from app.agents.notification.outbox_contracts import (
    OutboxErrorCode,
    OutboxStatus,
)
from app.agents.notification.outbox_repository import (
    PostgresOutboxRepository,
)
from app.agents.notification.outbox_worker import (
    OutboxWorker,
    WorkerOutcome,
)

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "app"
    / "agents"
    / "notification"
    / "migrations"
    / "001_create_notification_outbox.sql"
)

BASE_URL = "http://backend.test"

HISTORY_PATH = "/api/v1/internal/notifications"


# ============================================================
# 1. CONFIGURATION POSTGRESQL ISOLEE
# ============================================================


@pytest.fixture(scope="module")
def database_dsn():
    """Configure uniquement la base PostgreSQL dédiée aux tests."""

    dsn = os.getenv("AGENT3_OUTBOX_TEST_DSN")

    if not dsn:
        pytest.skip(
            "Base PostgreSQL de test non configurée."
        )

    config = conninfo_to_dict(dsn)

    permitted_parameters = {
        "host",
        "port",
        "dbname",
        "user",
        "password",
        "sslmode",
    }

    if (
        config.get("host") != "127.0.0.1"
        or config.get("port") != "55433"
        or config.get("dbname") != "agent3_outbox_test"
        or config.get("user") != "agent3_test"
        or set(config) - permitted_parameters
    ):
        pytest.fail(
            "Ces tests exigent la base PostgreSQL "
            "isolée de l'Agent 3."
        )

    # Empêche une résolution vers un autre serveur.
    safe_dsn = make_conninfo(
        dsn,
        hostaddr="127.0.0.1",
    )

    migration = MIGRATION_PATH.read_text(
        encoding="utf-8-sig",
    )

    with psycopg.connect(
        safe_dsn,
        connect_timeout=5,
    ) as connection:

        identity = connection.execute(
            "SELECT current_database(), session_user"
        ).fetchone()

        if identity != (
            "agent3_outbox_test",
            "agent3_test",
        ):
            pytest.fail(
                "Identité PostgreSQL de test incorrecte."
            )

        connection.execute(
            "CREATE SCHEMA IF NOT EXISTS agents"
        )

        connection.execute(
            migration,
            prepare=False,
        )

    return safe_dsn


@pytest.fixture
def message_ids():
    """Identifiants des messages créés par le test courant."""

    return []


@pytest.fixture
def new_history(message_ids):
    """Fabrique des messages F valides et uniques."""

    def create():
        history = NotificationHistory(
            id=uuid4(),
            incident_id=uuid4(),
            trace_id=str(uuid4()),
            approval_id=None,
            user_id=12,
            channel="EMAIL",
            recipient="admin@exemple.local",
            subject="[HIGH] Incident détecté",
            message="Message F du test d'intégration.",
            status="SENT",
            attempts=2,
            error=None,
            sent_at=datetime.now(UTC),
        )

        message_ids.append(history.id)

        return history

    return create


@pytest.fixture
def history(new_history):
    """Construit le message F principal du test."""

    return new_history()


@pytest.fixture
def repository(database_dsn, message_ids):
    """Prépare le vrai repository et nettoie les messages du test."""

    with psycopg.connect(
        database_dsn,
        connect_timeout=5,
    ) as connection:

        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM agents.notification_outbox
            """
        ).fetchone()

    if count != (0,):
        pytest.fail(
            "L'Outbox de test doit être vide "
            "avant les tests d'intégration."
        )

    repository = PostgresOutboxRepository(
        database_dsn,
    )

    try:
        yield repository

    finally:
        # Aucun TRUNCATE : uniquement les messages de ce test.
        with psycopg.connect(
            database_dsn,
            connect_timeout=5,
        ) as connection:

            for message_id in message_ids:
                connection.execute(
                    """
                    DELETE FROM agents.notification_outbox
                    WHERE id = %s
                    """,
                    (message_id,),
                )


# ============================================================
# 2. SIMULATION HTTP LARAVEL
# ============================================================


class SimulatedLaravel:
    """Simule Laravel sans effectuer de connexion réseau."""

    def __init__(self, *responses):
        self.responses = deque(responses)

        self.requests = []

        self.access_value = uuid4().hex

        self.token_provider = Mock(
            spec=KeycloakTokenProvider,
        )

        self.token_provider.get_token = AsyncMock(
            return_value=self.access_value,
        )

        self.before_reply = None

    async def handle(self, request):
        """Vérifie les requêtes HTTP et simule les réponses."""

        assert request.method == "POST"

        assert request.url.host == "backend.test"

        assert request.url.path == HISTORY_PATH

        assert request.headers["Authorization"] == (
            f"Bearer {self.access_value}"
        )

        assert "application/json" in (
            request.headers["Content-Type"]
        )

        payload = json.loads(
            request.content,
        )

        self.requests.append(payload)

        if self.before_reply is not None:
            await self.before_reply()

        if not self.responses:
            pytest.fail(
                "Une requête HTTP supplémentaire "
                "inattendue a été envoyée."
            )

        response = self.responses.popleft()

        if response is None:
            raise httpx.ReadTimeout(
                "Timeout HTTP simulé.",
                request=request,
            )

        return httpx.Response(
            status_code=response,
            json={"schema_version": "1.0"},
            request=request,
        )

    @asynccontextmanager
    async def client(self):
        """Construit le vrai LaravelHistoryClient."""

        transport = httpx.MockTransport(
            self.handle,
        )

        async with httpx.AsyncClient(
            transport=transport,
            trust_env=False,
        ) as http_client:

            yield LaravelHistoryClient(
                http_client=http_client,
                token_provider=self.token_provider,
                base_url=BASE_URL,
            )


# ============================================================
# 3. OUTILS DE CONTROLE DU TEMPS POSTGRESQL
# ============================================================


def make_retry_due(database_dsn, message_id):
    """Rend un retry immédiatement disponible sans attente réelle."""

    with psycopg.connect(
        database_dsn,
        connect_timeout=5,
    ) as connection:

        cursor = connection.execute(
            """
            UPDATE agents.notification_outbox
            SET available_at = clock_timestamp()
                - INTERVAL '1 second'
            WHERE id = %s
              AND status = 'RETRY'
            """,
            (message_id,),
        )

        assert cursor.rowcount == 1


def expire_lease(database_dsn, message_id):
    """Simule l'expiration du verrou d'un worker."""

    with psycopg.connect(
        database_dsn,
        connect_timeout=5,
    ) as connection:

        cursor = connection.execute(
            """
            UPDATE agents.notification_outbox
            SET locked_until = clock_timestamp()
                - INTERVAL '1 second'
            WHERE id = %s
              AND status = 'PROCESSING'
            """,
            (message_id,),
        )

        assert cursor.rowcount == 1


# ============================================================
# 4. PARCOURS NOMINAL
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("http_status", [200, 201])
async def test_integration_successful_delivery(
    repository,
    history,
    http_status,
):
    result = repository.enqueue(history)

    assert result.created is True

    pending = repository.get_record(history.id)

    assert pending is not None
    assert pending.status == OutboxStatus.PENDING

    laravel = SimulatedLaravel(http_status)

    async with laravel.client() as client:

        worker = OutboxWorker(
            repository,
            client,
        )

        outcome = await worker.run_once()

        assert outcome == WorkerOutcome.ACKNOWLEDGED

        # Confirmation Laravel : suppression réelle.
        assert repository.get_record(history.id) is None

        # Aucun autre message disponible.
        assert await worker.run_once() == WorkerOutcome.IDLE

    assert len(laravel.requests) == 1

    assert laravel.requests[0] == history.model_dump(
        mode="json",
    )


# ============================================================
# 5. OUTBOX VIDE
# ============================================================


@pytest.mark.asyncio
async def test_integration_empty_outbox(
    repository,
):
    laravel = SimulatedLaravel()

    async with laravel.client() as client:

        worker = OutboxWorker(
            repository,
            client,
        )

        outcome = await worker.run_once()

    assert outcome == WorkerOutcome.IDLE

    assert laravel.requests == []

    laravel.token_provider.get_token.assert_not_awaited()


# ============================================================
# 6. RETRY ET CONSERVATION DU MESSAGE ORIGINAL
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("first_response", "expected_error"),
    [
        (
            503,
            OutboxErrorCode.BACKEND_UNAVAILABLE,
        ),
        (
            None,
            OutboxErrorCode.NETWORK_ERROR,
        ),
    ],
)
async def test_integration_retry_preserves_message(
    repository,
    database_dsn,
    history,
    first_response,
    expected_error,
):
    repository.enqueue(history)

    original_payload = history.model_dump(
        mode="json",
    )

    laravel = SimulatedLaravel(
        first_response,
        200,
    )

    async with laravel.client() as client:

        first_worker = OutboxWorker(
            repository,
            client,
        )

        first_outcome = await first_worker.run_once()

        assert (
            first_outcome
            == WorkerOutcome.RETRY_SCHEDULED
        )

        saved = repository.get_record(history.id)

        # Le premier échec ne supprime pas le message.
        assert saved is not None

        assert saved.status == OutboxStatus.RETRY

        assert saved.attempts == 1

        assert saved.last_error == expected_error

        assert saved.last_http_status == first_response

        assert saved.lock_token is None
        assert saved.locked_until is None

        assert saved.available_at - saved.updated_at == (
            timedelta(seconds=1)
        )

        assert saved.payload.model_dump(
            mode="json",
        ) == original_payload

        # Simulation d'une échéance de retry non atteinte.
        with psycopg.connect(
            database_dsn,
            connect_timeout=5,
        ) as connection:

            connection.execute(
                """
                UPDATE agents.notification_outbox
                SET available_at = clock_timestamp()
                    + INTERVAL '1 hour'
                WHERE id = %s
                """,
                (history.id,),
            )

        assert (
            await first_worker.run_once()
            == WorkerOutcome.IDLE
        )

        assert len(laravel.requests) == 1

        # Déclenche le retry sans attendre une heure.
        make_retry_due(
            database_dsn,
            history.id,
        )

        # Nouveau repository et nouveau worker :
        # aucune dépendance à l'état en mémoire.
        restarted_repository = PostgresOutboxRepository(
            database_dsn,
        )

        restarted_worker = OutboxWorker(
            restarted_repository,
            client,
        )

        second_outcome = await restarted_worker.run_once()

        assert (
            second_outcome
            == WorkerOutcome.ACKNOWLEDGED
        )

        assert (
            restarted_repository.get_record(history.id)
            is None
        )

    # Exactement le même message F lors des deux transmissions.
    assert len(laravel.requests) == 2

    assert laravel.requests[0] == original_payload

    assert laravel.requests[1] == original_payload

    assert laravel.requests[0]["id"] == (
        laravel.requests[1]["id"]
    )

    # Le compteur des envois métier reste indépendant.
    assert laravel.requests[1]["attempts"] == 2


# ============================================================
# 7. REJET DEFINITIF ET BLOCAGE
# ============================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    (
        "http_status",
        "expected_status",
        "expected_outcome",
        "expected_error",
    ),
    [
        (
            409,
            OutboxStatus.REJECTED,
            WorkerOutcome.REJECTED,
            OutboxErrorCode.IDEMPOTENCY_CONFLICT,
        ),
        (
            422,
            OutboxStatus.REJECTED,
            WorkerOutcome.REJECTED,
            OutboxErrorCode.VALIDATION_ERROR,
        ),
        (
            401,
            OutboxStatus.BLOCKED,
            WorkerOutcome.BLOCKED,
            OutboxErrorCode.AUTHENTICATION_ERROR,
        ),
        (
            403,
            OutboxStatus.BLOCKED,
            WorkerOutcome.BLOCKED,
            OutboxErrorCode.AUTHENTICATION_ERROR,
        ),
        (
            204,
            OutboxStatus.BLOCKED,
            WorkerOutcome.BLOCKED,
            OutboxErrorCode.UNEXPECTED_RESPONSE,
        ),
        (
            302,
            OutboxStatus.BLOCKED,
            WorkerOutcome.BLOCKED,
            OutboxErrorCode.UNEXPECTED_RESPONSE,
        ),
        (
            429,
            OutboxStatus.BLOCKED,
            WorkerOutcome.BLOCKED,
            OutboxErrorCode.UNEXPECTED_RESPONSE,
        ),
    ],
)
async def test_integration_terminal_errors(
    repository,
    history,
    http_status,
    expected_status,
    expected_outcome,
    expected_error,
):
    repository.enqueue(history)

    laravel = SimulatedLaravel(http_status)

    async with laravel.client() as client:

        worker = OutboxWorker(
            repository,
            client,
        )

        outcome = await worker.run_once()

        assert outcome == expected_outcome

        saved = repository.get_record(history.id)

        assert saved is not None

        assert saved.status == expected_status

        assert saved.last_error == expected_error

        assert saved.last_http_status == http_status

        assert saved.attempts == 1

        assert saved.lock_token is None

        assert saved.locked_until is None

        assert saved.payload == history

        # Les messages terminaux ne sont plus réservés.
        assert (
            await worker.run_once()
            == WorkerOutcome.IDLE
        )

    assert len(laravel.requests) == 1


# ============================================================
# 8. ECHEC DU FOURNISSEUR KEYCLOAK
# ============================================================


@pytest.mark.asyncio
async def test_integration_keycloak_failure(
    repository,
    history,
):
    repository.enqueue(history)

    laravel = SimulatedLaravel()

    laravel.token_provider.get_token.side_effect = (
        KeycloakAuthError(
            "Fournisseur d'authentification indisponible."
        )
    )

    async with laravel.client() as client:

        worker = OutboxWorker(
            repository,
            client,
        )

        outcome = await worker.run_once()

        assert outcome == WorkerOutcome.BLOCKED

        saved = repository.get_record(history.id)

        assert saved is not None

        assert saved.status == OutboxStatus.BLOCKED

        assert saved.last_error == (
            OutboxErrorCode.AUTH_PROVIDER_ERROR
        )

        assert saved.last_http_status is None

        assert saved.payload == history

        assert saved.lock_token is None

        assert saved.locked_until is None

        assert (
            await worker.run_once()
            == WorkerOutcome.IDLE
        )

    # Aucune tentative HTTP Laravel sans authentification.
    assert laravel.requests == []


# ============================================================
# 9. RECUPERATION APRES INTERRUPTION D'UN WORKER
# ============================================================


@pytest.mark.asyncio
async def test_integration_recovers_expired_lease(
    repository,
    database_dsn,
    history,
):
    repository.enqueue(history)

    # Premier worker : réserve, puis disparaît avant l'envoi.
    first_claim = repository.claim(
        lease_seconds=60,
    )

    assert first_claim is not None

    assert first_claim.attempts == 1

    assert first_claim.lock_token is not None

    expire_lease(
        database_dsn,
        history.id,
    )

    restarted_repository = PostgresOutboxRepository(
        database_dsn,
    )

    laravel = SimulatedLaravel(201)

    async def check_recovered_message():
        claimed = restarted_repository.get_record(
            history.id,
        )

        assert claimed is not None

        assert claimed.status == OutboxStatus.PROCESSING

        assert claimed.attempts == 2

        assert claimed.lock_token != first_claim.lock_token

        assert claimed.payload == history

    laravel.before_reply = check_recovered_message

    async with laravel.client() as client:

        restarted_worker = OutboxWorker(
            restarted_repository,
            client,
        )

        outcome = await restarted_worker.run_once()

        assert outcome == WorkerOutcome.ACKNOWLEDGED

    assert restarted_repository.get_record(history.id) is None

    assert len(laravel.requests) == 1

    assert laravel.requests[0] == history.model_dump(
        mode="json",
    )


# ============================================================
# 10. EXPIRATION DU VERROU PENDANT LA REPONSE HTTP
# ============================================================


@pytest.mark.asyncio
async def test_integration_lost_lease_after_laravel_success(
    repository,
    database_dsn,
    history,
):
    repository.enqueue(history)

    laravel = SimulatedLaravel(
        201,
        200,
    )

    async def expire_before_confirmation():
        expire_lease(
            database_dsn,
            history.id,
        )

    laravel.before_reply = expire_before_confirmation

    async with laravel.client() as client:

        first_worker = OutboxWorker(
            repository,
            client,
        )

        first_outcome = await first_worker.run_once()

        assert first_outcome == WorkerOutcome.LEASE_LOST

        # Malgré le succès HTTP, un worker qui a perdu
        # son verrou ne peut plus supprimer le message.
        saved = repository.get_record(history.id)

        assert saved is not None

        assert saved.status == OutboxStatus.PROCESSING

        assert saved.payload == history

        # Le nouveau worker récupère le message expiré.
        laravel.before_reply = None

        second_repository = PostgresOutboxRepository(
            database_dsn,
        )

        second_worker = OutboxWorker(
            second_repository,
            client,
        )

        second_outcome = await second_worker.run_once()

        assert (
            second_outcome
            == WorkerOutcome.ACKNOWLEDGED
        )

    assert repository.get_record(history.id) is None

    assert len(laravel.requests) == 2

    assert laravel.requests[0] == laravel.requests[1]


# ============================================================
# 11. CONCURRENCE ENTRE DEUX WORKERS
# ============================================================


@pytest.mark.asyncio
async def test_integration_two_workers_do_not_send_same_message(
    repository,
    database_dsn,
    history,
):
    repository.enqueue(history)

    sending_started = asyncio.Event()

    allow_delivery = asyncio.Event()

    laravel = SimulatedLaravel(201)

    async def hold_http_response():
        sending_started.set()

        await allow_delivery.wait()

    laravel.before_reply = hold_http_response

    second_repository = PostgresOutboxRepository(
        database_dsn,
    )

    async with laravel.client() as client:

        first_worker = OutboxWorker(
            repository,
            client,
        )

        second_worker = OutboxWorker(
            second_repository,
            client,
        )

        first_task = asyncio.create_task(
            first_worker.run_once(),
        )

        try:
            # Le premier worker détient la réservation.
            await asyncio.wait_for(
                sending_started.wait(),
                timeout=15,
            )

            active = repository.get_record(history.id)

            assert active is not None

            assert active.status == OutboxStatus.PROCESSING

            # Le deuxième worker ne doit pas envoyer le message.
            second_outcome = await asyncio.wait_for(
                second_worker.run_once(),
                timeout=15,
            )

            assert second_outcome == WorkerOutcome.IDLE

            assert len(laravel.requests) == 1

        finally:
            allow_delivery.set()

            first_outcome = await asyncio.wait_for(
                first_task,
                timeout=15,
            )

        assert (
            first_outcome
            == WorkerOutcome.ACKNOWLEDGED
        )

    assert repository.get_record(history.id) is None

    assert len(laravel.requests) == 1


# ============================================================
# 12. IDEMPOTENCE DE L'INSERTION ET TRANSMISSION
# ============================================================


@pytest.mark.asyncio
async def test_integration_duplicate_enqueue_sends_only_once(
    repository,
    history,
):
    first = repository.enqueue(history)

    second = repository.enqueue(history)

    assert first.created is True

    assert second.created is False

    assert first.id == second.id

    laravel = SimulatedLaravel(201)

    async with laravel.client() as client:

        worker = OutboxWorker(
            repository,
            client,
        )

        assert (
            await worker.run_once()
            == WorkerOutcome.ACKNOWLEDGED
        )

        assert (
            await worker.run_once()
            == WorkerOutcome.IDLE
        )

    assert len(laravel.requests) == 1

    assert repository.get_record(history.id) is None


# ============================================================
# 13. WORKER CONTINU AVEC POSTGRESQL REEL
# ============================================================


@pytest.mark.asyncio
async def test_integration_run_forever_processes_multiple_messages(
    repository,
    new_history,
):
    first_history = new_history()

    second_history = new_history()

    repository.enqueue(first_history)

    repository.enqueue(second_history)

    stop_event = asyncio.Event()

    laravel = SimulatedLaravel(
        201,
        201,
    )

    async def stop_after_second_message():
        if len(laravel.requests) == 2:
            stop_event.set()

    laravel.before_reply = stop_after_second_message

    async with laravel.client() as client:

        worker = OutboxWorker(
            repository,
            client,
        )

        await asyncio.wait_for(
            worker.run_forever(
                stop_event,
                poll_interval_seconds=0.05,
                error_delay_seconds=0.05,
            ),
            timeout=15,
        )

    assert stop_event.is_set()

    assert len(laravel.requests) == 2

    delivered_ids = {
        payload["id"]
        for payload in laravel.requests
    }

    assert delivered_ids == {
        str(first_history.id),
        str(second_history.id),
    }

    assert repository.get_record(first_history.id) is None

    assert repository.get_record(second_history.id) is None