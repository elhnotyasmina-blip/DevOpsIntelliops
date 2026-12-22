"""Tests du client Laravel d'historisation (message F)."""

import json
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest

from app.agents.notification.history_client import (
    HistoryClientError,
    LaravelHistoryClient,
)
from app.agents.notification.history_contracts import NotificationHistory

BASE_URL = "http://backend:8080"
TOKEN = uuid4().hex


class FakeTokenProvider:
    """Fournisseur de token simulé pour les tests."""

    def __init__(self, token: str = TOKEN) -> None:
        self.token = token
        self.calls = 0

    async def get_token(self) -> str:
        self.calls += 1
        return self.token

    async def refresh_after_unauthorized(
        self,
        rejected_token: str,
    ) -> str:
        raise AssertionError(
            "Le message F ne doit pas renouveler le token sur HTTP 401."
        )


@pytest.fixture
def history() -> NotificationHistory:
    """Construit un résultat de notification valide."""

    return NotificationHistory(
        id=uuid4(),
        trace_id=str(uuid4()),
        incident_id=uuid4(),
        user_id=12,
        channel="EMAIL",
        recipient="ahmed@exemple.local",
        subject="[HIGH] Incident détecté",
        message="Une anomalie a été détectée.",
        status="SENT",
        attempts=2,
        sent_at=datetime.now(UTC),
    )


# =========================================================
# 1. Envoi réussi et authentification
# =========================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [200, 201])
async def test_send_history_success(history, status_code):
    provider = FakeTokenProvider()

    def handler(request):
        assert request.method == "POST"
        assert str(request.url) == (
            f"{BASE_URL}/api/v1/internal/notifications"
        )

        assert request.headers["Authorization"] == f"Bearer {TOKEN}"
        assert request.headers["Accept"] == "application/json"
        assert request.headers["Content-Type"] == "application/json"

        payload = json.loads(request.content)

        assert payload == history.model_dump(mode="json")

        return httpx.Response(status_code)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        auth=("default-user", "default-password"),
    ) as http_client:
        client = LaravelHistoryClient(
            http_client,
            provider,
            BASE_URL + "/",
        )

        result = await client.send_history(history)

    assert result == status_code
    assert provider.calls == 1


# =========================================================
# 2. Gestion des réponses HTTP
# =========================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "retryable"),
    [
        (400, False),
        (401, False),
        (403, False),
        (404, False),
        (409, False),
        (422, False),
        (429, False),
        (500, True),
        (502, True),
        (503, True),
        (599, True),
        (204, False),
    ],
)
async def test_http_error_classification(
    history,
    status_code,
    retryable,
):
    provider = FakeTokenProvider()
    requests = []

    def handler(request):
        requests.append(request)

        return httpx.Response(
            status_code,
            text="PRIVATE_BACKEND_ERROR",
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = LaravelHistoryClient(
            http_client,
            provider,
            BASE_URL,
        )

        with pytest.raises(HistoryClientError) as exc:
            await client.send_history(history)

    assert exc.value.status_code == status_code
    assert exc.value.retryable is retryable
    assert "PRIVATE_BACKEND_ERROR" not in str(exc.value)
    assert TOKEN not in str(exc.value)

    # Un seul envoi : aucune nouvelle tentative automatique.
    assert len(requests) == 1
    assert provider.calls == 1


# =========================================================
# 3. Validation de l'URL Laravel
# =========================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "base_url",
    [
        "backend:8080",
        "ftp://backend",
        "http://",
        "http://backend:invalid",
        "http://user:password@backend",
        "http://backend/api",
        "http://backend?secret=value",
        "http://backend#fragment",
    ],
)
async def test_invalid_backend_url(base_url):
    provider = FakeTokenProvider()

    async with httpx.AsyncClient() as http_client:
        with pytest.raises(ValueError):
            LaravelHistoryClient(
                http_client,
                provider,
                base_url,
            )

    assert provider.calls == 0


# =========================================================
# 4. Validation du token
# =========================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_token",
    [
        "",
        "invalid token",
        "invalid\r\nAuthorization: injected",
        "private?token",
    ],
)
async def test_invalid_token_is_rejected(history, invalid_token):
    provider = FakeTokenProvider(invalid_token)

    def handler(request):
        raise AssertionError(
            "Aucune requête HTTP ne doit être envoyée."
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = LaravelHistoryClient(
            http_client,
            provider,
            BASE_URL,
        )

        with pytest.raises(HistoryClientError) as exc:
            await client.send_history(history)

    assert exc.value.retryable is False
    assert exc.value.status_code is None


# =========================================================
# 5. Gestion des erreurs réseau
# =========================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error_class",
    [
        httpx.ConnectError,
        httpx.ReadTimeout,
        httpx.ReadError,
    ],
)
async def test_network_error_is_retryable(history, error_class):
    provider = FakeTokenProvider()

    def handler(request):
        raise error_class(
            "PRIVATE_NETWORK_ERROR",
            request=request,
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = LaravelHistoryClient(
            http_client,
            provider,
            BASE_URL,
        )

        with pytest.raises(HistoryClientError) as exc:
            await client.send_history(history)

    assert exc.value.retryable is True
    assert exc.value.status_code is None
    assert "PRIVATE_NETWORK_ERROR" not in str(exc.value)


# =========================================================
# 6. Protection contre les redirections
# =========================================================


@pytest.mark.asyncio
async def test_redirect_is_not_followed(history):
    provider = FakeTokenProvider()
    requests = []

    def handler(request):
        requests.append(request)

        return httpx.Response(
            302,
            headers={
                "Location": "https://external.example",
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
    ) as http_client:
        client = LaravelHistoryClient(
            http_client,
            provider,
            BASE_URL,
        )

        with pytest.raises(HistoryClientError) as exc:
            await client.send_history(history)

    assert exc.value.status_code == 302
    assert exc.value.retryable is False
    assert len(requests) == 1


# =========================================================
# 7. Conservation du contenu lors d'un renvoi
# =========================================================


@pytest.mark.asyncio
async def test_retry_preserves_message(history):
    provider = FakeTokenProvider()
    requests = []
    responses = [503, 201]

    def handler(request):
        requests.append(json.loads(request.content))

        return httpx.Response(responses.pop(0))

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = LaravelHistoryClient(
            http_client,
            provider,
            BASE_URL,
        )

        with pytest.raises(HistoryClientError) as exc:
            await client.send_history(history)

        assert exc.value.retryable is True

        # Simule un renvoi déclenché par le futur worker Outbox.
        result = await client.send_history(history)

    assert result == 201
    assert len(requests) == 2
    assert requests[0] == requests[1]
    assert requests[0]["id"] == str(history.id)
    assert requests[0]["attempts"] == history.attempts
    assert provider.calls == 2


# =========================================================
# 8. Validation de l'objet transmis
# =========================================================


@pytest.mark.asyncio
async def test_invalid_history_object_is_rejected():
    provider = FakeTokenProvider()

    def handler(request):
        raise AssertionError(
            "Aucune requête HTTP ne doit être envoyée."
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = LaravelHistoryClient(
            http_client,
            provider,
            BASE_URL,
        )

        with pytest.raises(TypeError):
            await client.send_history(None)

    assert provider.calls == 0


# =========================================================
# 9. Indisponibilité du fournisseur de token
# =========================================================


@pytest.mark.asyncio
async def test_token_provider_failure(history):
    class FailingTokenProvider(FakeTokenProvider):
        async def get_token(self) -> str:
            raise RuntimeError("Authentification indisponible.")

    def handler(request):
        raise AssertionError(
            "Aucune requête Laravel ne doit être envoyée."
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = LaravelHistoryClient(
            http_client,
            FailingTokenProvider(),
            BASE_URL,
        )

        with pytest.raises(
            RuntimeError,
            match="Authentification indisponible",
        ):
            await client.send_history(history)