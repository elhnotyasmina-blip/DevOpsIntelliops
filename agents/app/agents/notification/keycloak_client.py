"""Authentification Keycloak de l'Agent 3 Notification."""

import asyncio
import re
import time
from collections.abc import Callable

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

CLIENT_ID = "intelliops-agent-notification"
REFRESH_MARGIN = 30.0


class KeycloakAuthError(RuntimeError):
    """Erreur sécurisée d'authentification Keycloak."""


class TokenResponse(BaseModel):
    """Réponse du serveur OAuth2."""

    model_config = ConfigDict(
        extra="ignore",
        hide_input_in_errors=True,
    )

    access_token: SecretStr
    token_type: str
    expires_in: int = Field(gt=0, strict=True)

    @field_validator("access_token")
    @classmethod
    def validate_token(cls, value: SecretStr) -> SecretStr:
        token = value.get_secret_value()

        if re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token) is None:
            raise ValueError("Format du jeton invalide.")

        return value

    @field_validator("token_type")
    @classmethod
    def validate_token_type(cls, value: str) -> str:
        if value.lower() != "bearer":
            raise ValueError("Type de jeton non supporté.")

        return value


class KeycloakTokenProvider:
    """Obtient et renouvelle le JWT de l'Agent 3."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        issuer: str,
        client_secret: SecretStr,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not client_secret.get_secret_value():
            raise ValueError("Le secret Keycloak est obligatoire.")

        url = httpx.URL(issuer)

        if (
            url.scheme not in ("http", "https")
            or not url.host
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Émetteur Keycloak invalide.")

        self._http_client = http_client
        self._token_url = (
            issuer.rstrip("/")
            + "/protocol/openid-connect/token"
        )
        self._client_secret = client_secret
        self._clock = clock

        self._token: SecretStr | None = None
        self._refresh_at = 0.0
        self._lock = asyncio.Lock()

    async def get_token(self) -> str:
        """Retourne un jeton valide ou en demande un nouveau."""

        async with self._lock:
            return await self._get_token_locked()

    async def refresh_after_unauthorized(
        self,
        rejected_token: str,
    ) -> str:
        """Renouvelle le jeton rejeté par le backend."""

        async with self._lock:
            if (
                self._token is not None
                and self._token.get_secret_value() == rejected_token
            ):
                self._token = None
                self._refresh_at = 0.0

            return await self._get_token_locked()

    async def _get_token_locked(self) -> str:
        """Réutilise le cache avant de solliciter Keycloak."""

        if (
            self._token is not None
            and self._clock() < self._refresh_at
        ):
            return self._token.get_secret_value()

        requested_at = self._clock()

        try:
            response = await self._http_client.post(
                self._token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": CLIENT_ID,
                    "client_secret": (
                        self._client_secret.get_secret_value()
                    ),
                },
                timeout=10.0,
                follow_redirects=False,
            )

        except httpx.HTTPError:
            raise KeycloakAuthError(
                "Impossible de contacter Keycloak."
            ) from None

        if response.status_code != 200:
            raise KeycloakAuthError(
                f"Authentification Keycloak refusée "
                f"(HTTP {response.status_code})."
            )

        try:
            result = TokenResponse.model_validate(
                response.json()
            )

        except ValueError:
            raise KeycloakAuthError(
                "Réponse Keycloak invalide."
            ) from None

        expires_at = requested_at + result.expires_in

        if self._clock() >= expires_at:
            raise KeycloakAuthError(
                "Le jeton reçu est déjà expiré."
            )

        self._token = result.access_token
        self._refresh_at = expires_at - REFRESH_MARGIN

        return self._token.get_secret_value()
