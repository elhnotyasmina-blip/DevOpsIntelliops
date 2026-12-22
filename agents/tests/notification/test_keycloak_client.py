"""Tests unitaires de l'authentification Keycloak."""

import asyncio
from urllib.parse import parse_qs
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.agents.notification.keycloak_client import (
    CLIENT_ID,
    KeycloakAuthError,
    KeycloakTokenProvider,
)

ISSUER = "http://keycloak:8080/realms/intelliops"
TOKEN_URL = f"{ISSUER}/protocol/openid-connect/token"


class FakeClock:
    """Horloge contrôlée pour tester l'expiration."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_provider(
    client: httpx.AsyncClient,
    clock: FakeClock,
) -> KeycloakTokenProvider:
    return KeycloakTokenProvider(
        http_client=client,
        issuer=ISSUER,
        client_secret=SecretStr(uuid4().hex),
        clock=clock,
    )


def token_response(token: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": 300,
        },
    )


@pytest.mark.asyncio
async def test_client_credentials_request() -> None:
    credential = uuid4().hex
    token = uuid4().hex

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == TOKEN_URL

        data = parse_qs(request.content.decode())

        assert data["grant_type"] == ["client_credentials"]
        assert data["client_id"] == [CLIENT_ID]
        assert data["client_secret"] == [credential]

        return token_response(token)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = KeycloakTokenProvider(
            http_client=client,
            issuer=ISSUER,
            client_secret=SecretStr(credential),
        )

        assert await provider.get_token() == token


@pytest.mark.asyncio
async def test_token_cache_and_renewal() -> None:
    clock = FakeClock()
    tokens = [uuid4().hex, uuid4().hex]
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls

        response = token_response(tokens[calls])
        calls += 1

        return response

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = make_provider(client, clock)

        assert await provider.get_token() == tokens[0]
        assert calls == 1

        clock.advance(269)

        assert await provider.get_token() == tokens[0]
        assert calls == 1

        clock.advance(1)

        assert await provider.get_token() == tokens[1]
        assert calls == 2


@pytest.mark.asyncio
async def test_concurrent_requests_share_token() -> None:
    token = uuid4().hex
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls

        calls += 1
        await asyncio.sleep(0)

        return token_response(token)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = make_provider(client, FakeClock())

        results = await asyncio.gather(
            *(provider.get_token() for _ in range(5))
        )

        assert results == [token] * 5
        assert calls == 1


@pytest.mark.asyncio
async def test_refresh_after_unauthorized() -> None:
    tokens = [uuid4().hex, uuid4().hex]
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls

        response = token_response(tokens[calls])
        calls += 1

        return response

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = make_provider(client, FakeClock())

        first = await provider.get_token()

        second = await provider.refresh_after_unauthorized(
            first
        )

        assert first == tokens[0]
        assert second == tokens[1]
        assert calls == 2

        # Un ancien 401 ne doit pas invalider le nouveau JWT.
        assert (
            await provider.refresh_after_unauthorized(first)
            == second
        )

        assert calls == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code",
    [302, 400, 401, 403, 503],
)
async def test_http_error_is_sanitized(
    status_code: int,
) -> None:
    marker = uuid4().hex
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls

        calls += 1

        return httpx.Response(
            status_code,
            text=marker,
            headers={
                "Location": "http://other.internal/token",
            },
        )

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(
        transport=transport,
        follow_redirects=True,
    ) as client:
        provider = make_provider(client, FakeClock())

        with pytest.raises(KeycloakAuthError) as error:
            await provider.get_token()

        assert marker not in str(error.value)
        assert str(status_code) in str(error.value)
        assert calls == 1


@pytest.mark.asyncio
async def test_invalid_json_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text="invalid-json",
        )

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = make_provider(client, FakeClock())

        with pytest.raises(
            KeycloakAuthError,
            match="Réponse Keycloak invalide",
        ):
            await provider.get_token()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("access_token", ""),
        ("access_token", "\r\n"),
        ("token_type", "Basic"),
        ("expires_in", 0),
        ("expires_in", "300"),
        ("expires_in", True),
    ],
)
async def test_invalid_token_response(
    field: str,
    value: object,
) -> None:
    payload: dict[str, object] = {
        "access_token": uuid4().hex,
        "token_type": "Bearer",
        "expires_in": 300,
    }

    payload[field] = value

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = make_provider(client, FakeClock())

        with pytest.raises(KeycloakAuthError):
            await provider.get_token()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field",
    ["access_token", "token_type", "expires_in"],
)
async def test_missing_token_field(field: str) -> None:
    payload: dict[str, object] = {
        "access_token": uuid4().hex,
        "token_type": "Bearer",
        "expires_in": 300,
    }

    del payload[field]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = make_provider(client, FakeClock())

        with pytest.raises(KeycloakAuthError):
            await provider.get_token()


@pytest.mark.asyncio
async def test_keycloak_timeout() -> None:
    marker = uuid4().hex

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(
            marker,
            request=request,
        )

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = make_provider(client, FakeClock())

        with pytest.raises(KeycloakAuthError) as error:
            await provider.get_token()

        assert marker not in str(error.value)


@pytest.mark.asyncio
async def test_token_expired_during_request() -> None:
    clock = FakeClock()

    def handler(request: httpx.Request) -> httpx.Response:
        clock.advance(300)
        return token_response(uuid4().hex)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        provider = make_provider(client, clock)

        with pytest.raises(
            KeycloakAuthError,
            match="déjà expiré",
        ):
            await provider.get_token()


@pytest.mark.asyncio
async def test_empty_client_secret_is_rejected() -> None:
    async with httpx.AsyncClient() as client:
        with pytest.raises(ValueError):
            KeycloakTokenProvider(
                http_client=client,
                issuer=ISSUER,
                client_secret=SecretStr(""),
            )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "issuer",
    ["", "ftp://keycloak/realms/intelliops"],
)
async def test_invalid_issuer_is_rejected(
    issuer: str,
) -> None:
    async with httpx.AsyncClient() as client:
        with pytest.raises(ValueError):
            KeycloakTokenProvider(
                http_client=client,
                issuer=issuer,
                client_secret=SecretStr(uuid4().hex),
            )