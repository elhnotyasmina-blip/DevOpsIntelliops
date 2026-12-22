"""Tests du client Laravel de récupération des destinataires."""

from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.agents.notification.keycloak_client import (
    KeycloakAuthError,
    KeycloakTokenProvider,
)
from app.agents.notification.recipient_client import (
    LaravelRecipientClient,
    RecipientClientError,
    TokenProvider,
)

BASE_URL = "http://backend-internal"
ISSUER = "http://keycloak:8080/realms/intelliops"


class FakeTokenProvider:
    """Simule le fournisseur de jetons Keycloak."""

    def __init__(self) -> None:
        self.initial = uuid4().hex
        self.replacement = uuid4().hex

        self.get_calls = 0
        self.refresh_calls: list[str] = []

        self.fail_get = False
        self.fail_refresh = False

    async def get_token(self) -> str:
        self.get_calls += 1

        if self.fail_get:
            raise KeycloakAuthError(
                "Authentification indisponible."
            )

        return self.initial

    async def refresh_after_unauthorized(
        self,
        rejected_token: str,
    ) -> str:
        self.refresh_calls.append(rejected_token)

        if self.fail_refresh:
            raise KeycloakAuthError(
                "Renouvellement impossible."
            )

        return self.replacement


def make_payload(
    incident_id: UUID,
) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "incident_id": str(incident_id),
        "recipients": [
            {
                "user_id": 12,
                "email": "ahmed@exemple.local",
            },
            {
                "user_id": 13,
                "email": "service@exemple.local",
            },
        ],
    }


def make_client(
    http_client: httpx.AsyncClient,
    token_provider: TokenProvider,
) -> LaravelRecipientClient:
    return LaravelRecipientClient(
        http_client=http_client,
        token_provider=token_provider,
        base_url=BASE_URL,
    )


@pytest.mark.asyncio
async def test_get_recipients_success() -> None:
    incident_id = uuid4()
    tokens = FakeTokenProvider()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"

        assert str(request.url) == (
            f"{BASE_URL}/api/v1/internal/incidents/"
            f"{incident_id}/recipients"
        )

        assert request.headers["Authorization"] == (
            f"Bearer {tokens.initial}"
        )

        assert request.headers["Accept"] == "application/json"

        return httpx.Response(
            200,
            json=make_payload(incident_id),
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(http_client, tokens)

        result = await client.get_recipients(incident_id)

        assert result.incident_id == incident_id
        assert len(result.recipients) == 2
        assert result.recipients[0].user_id == 12
        assert result.recipients[1].user_id == 13
        assert tokens.get_calls == 1
        assert tokens.refresh_calls == []


@pytest.mark.asyncio
async def test_empty_recipients() -> None:
    incident_id = uuid4()
    tokens = FakeTokenProvider()

    payload = make_payload(incident_id)
    payload["recipients"] = []

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(http_client, tokens)

        result = await client.get_recipients(incident_id)

        assert result.recipients == ()


@pytest.mark.asyncio
async def test_401_refreshes_token_once() -> None:
    incident_id = uuid4()
    tokens = FakeTokenProvider()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1

        if calls == 1:
            assert request.headers["Authorization"] == (
                f"Bearer {tokens.initial}"
            )
            return httpx.Response(401)

        assert request.headers["Authorization"] == (
            f"Bearer {tokens.replacement}"
        )

        return httpx.Response(
            200,
            json=make_payload(incident_id),
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(http_client, tokens)

        result = await client.get_recipients(incident_id)

        assert len(result.recipients) == 2
        assert calls == 2
        assert tokens.refresh_calls == [tokens.initial]


@pytest.mark.asyncio
async def test_second_401_stops_request() -> None:
    incident_id = uuid4()
    tokens = FakeTokenProvider()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1

        return httpx.Response(401)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(http_client, tokens)

        with pytest.raises(RecipientClientError) as error:
            await client.get_recipients(incident_id)

        assert error.value.status_code == 401
        assert calls == 2
        assert len(tokens.refresh_calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code",
    [302, 403, 404, 429, 500, 503],
)
async def test_other_http_errors_are_not_retried(
    status_code: int,
) -> None:
    incident_id = uuid4()
    tokens = FakeTokenProvider()
    marker = uuid4().hex
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1

        return httpx.Response(
            status_code,
            text=marker,
            headers={
                "Location": "http://other.internal",
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
    ) as http_client:
        client = make_client(http_client, tokens)

        with pytest.raises(RecipientClientError) as error:
            await client.get_recipients(incident_id)

        assert error.value.status_code == status_code
        assert marker not in str(error.value)
        assert calls == 1
        assert tokens.refresh_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "2.0"),
        ("incident_id", "invalid-uuid"),
        ("recipients", None),
        ("unexpected_field", True),
    ],
)
async def test_invalid_response_is_rejected(
    field: str,
    value: object,
) -> None:
    incident_id = uuid4()
    payload = make_payload(incident_id)
    payload[field] = value

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(
            http_client,
            FakeTokenProvider(),
        )

        with pytest.raises(
            RecipientClientError,
            match="Réponse destinataires Laravel invalide",
        ):
            await client.get_recipients(incident_id)


@pytest.mark.asyncio
async def test_invalid_json_is_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="invalid-json")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(
            http_client,
            FakeTokenProvider(),
        )

        with pytest.raises(RecipientClientError):
            await client.get_recipients(uuid4())


@pytest.mark.asyncio
async def test_wrong_incident_id_is_rejected() -> None:
    incident_id = uuid4()
    wrong_incident_id = uuid4()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=make_payload(wrong_incident_id),
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(
            http_client,
            FakeTokenProvider(),
        )

        with pytest.raises(
            RecipientClientError,
            match="Identifiant d'incident incohérent",
        ):
            await client.get_recipients(incident_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exception_type",
    [httpx.ReadTimeout, httpx.ConnectError],
)
async def test_network_error_is_sanitized(
    exception_type: type[httpx.RequestError],
) -> None:
    marker = uuid4().hex

    def handler(request: httpx.Request) -> httpx.Response:
        raise exception_type(
            marker,
            request=request,
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(
            http_client,
            FakeTokenProvider(),
        )

        with pytest.raises(RecipientClientError) as error:
            await client.get_recipients(uuid4())

        assert marker not in str(error.value)
        assert error.value.status_code is None


@pytest.mark.asyncio
async def test_invalid_bearer_is_rejected() -> None:
    tokens = FakeTokenProvider()
    tokens.initial = f"{uuid4().hex}\r\n"

    def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("Aucune requête HTTP ne doit être envoyée.")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(http_client, tokens)

        with pytest.raises(
            RecipientClientError,
            match="Format du jeton",
        ):
            await client.get_recipients(uuid4())


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "base_url",
    [
        "ftp://backend-internal",
        "http://backend-internal?invalid=true",
    ],
)
async def test_invalid_backend_url(
    base_url: str,
) -> None:
    async with httpx.AsyncClient() as http_client:
        with pytest.raises(ValueError):
            LaravelRecipientClient(
                http_client=http_client,
                token_provider=FakeTokenProvider(),
                base_url=base_url,
            )


@pytest.mark.asyncio
async def test_authentication_failure_prevents_request() -> None:
    tokens = FakeTokenProvider()
    tokens.fail_get = True

    def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("Laravel ne doit pas être contacté.")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(http_client, tokens)

        with pytest.raises(KeycloakAuthError):
            await client.get_recipients(uuid4())


@pytest.mark.asyncio
async def test_refresh_failure_prevents_retry() -> None:
    tokens = FakeTokenProvider()
    tokens.fail_refresh = True
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1

        return httpx.Response(401)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = make_client(http_client, tokens)

        with pytest.raises(KeycloakAuthError):
            await client.get_recipients(uuid4())

        assert calls == 1
        assert len(tokens.refresh_calls) == 1


@pytest.mark.asyncio
async def test_keycloak_laravel_integration() -> None:
    incident_id = uuid4()
    issued_tokens = [uuid4().hex, uuid4().hex]

    token_calls = 0
    laravel_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls, laravel_calls

        if request.method == "POST":
            assert str(request.url) == (
                f"{ISSUER}/protocol/openid-connect/token"
            )

            token = issued_tokens[token_calls]
            token_calls += 1

            return httpx.Response(
                200,
                json={
                    "access_token": token,
                    "token_type": "Bearer",
                    "expires_in": 300,
                },
            )

        laravel_calls += 1

        if laravel_calls == 1:
            assert request.headers["Authorization"] == (
                f"Bearer {issued_tokens[0]}"
            )

            return httpx.Response(401)

        assert request.headers["Authorization"] == (
            f"Bearer {issued_tokens[1]}"
        )

        return httpx.Response(
            200,
            json=make_payload(incident_id),
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as http_client:
        token_provider = KeycloakTokenProvider(
            http_client=http_client,
            issuer=ISSUER,
            client_secret=SecretStr(uuid4().hex),
        )

        client = make_client(
            http_client,
            token_provider,
        )

        result = await client.get_recipients(incident_id)

        assert len(result.recipients) == 2
        assert token_calls == 2
        assert laravel_calls == 2