"""Client Laravel de récupération des destinataires (message E)."""

import re
from typing import Protocol
from uuid import UUID

import httpx

from app.agents.notification.recipient_contracts import (
    RecipientResponse,
)


class TokenProvider(Protocol):
    """Interface d'authentification du client Laravel."""

    async def get_token(self) -> str: ...

    async def refresh_after_unauthorized(
        self,
        rejected_token: str,
    ) -> str: ...


class RecipientClientError(RuntimeError):
    """Erreur sécurisée du client Laravel."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code


class LaravelRecipientClient:
    """Récupère les destinataires autorisés d'un incident."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        token_provider: TokenProvider,
        base_url: str,
    ) -> None:
        try:
            url = httpx.URL(base_url)

        except httpx.InvalidURL:
            raise ValueError(
                "URL du backend Laravel invalide."
            ) from None

        if (
            url.scheme not in ("http", "https")
            or not url.host
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in ("", "/")
        ):
            raise ValueError(
                "URL du backend Laravel invalide."
            )

        self._http_client = http_client
        self._token_provider = token_provider
        self._base_url = str(url).rstrip("/")

    async def get_recipients(
        self,
        incident_id: UUID,
    ) -> RecipientResponse:
        """Récupère et valide le message E de Laravel."""

        if not isinstance(incident_id, UUID):
            raise TypeError(
                "L'identifiant de l'incident doit être un UUID."
            )

        token = await self._token_provider.get_token()

        response = await self._request(
            incident_id,
            token,
        )

        # Un seul renouvellement en cas de HTTP 401.
        if response.status_code == 401:
            token = (
                await self._token_provider
                .refresh_after_unauthorized(token)
            )

            response = await self._request(
                incident_id,
                token,
            )

        if response.status_code != 200:
            raise RecipientClientError(
                f"Erreur API Laravel "
                f"(HTTP {response.status_code}).",
                status_code=response.status_code,
            )

        try:
            result = RecipientResponse.model_validate(
                response.json()
            )

        except ValueError:
            raise RecipientClientError(
                "Réponse destinataires Laravel invalide."
            ) from None

        # Vérifie que Laravel répond pour le bon incident.
        if result.incident_id != incident_id:
            raise RecipientClientError(
                "Identifiant d'incident incohérent."
            )

        return result

    async def _request(
        self,
        incident_id: UUID,
        token: str,
    ) -> httpx.Response:
        """Effectue une requête HTTP authentifiée."""

        if re.fullmatch(
            r"[A-Za-z0-9._~+/-]+=*",
            token,
        ) is None:
            raise RecipientClientError(
                "Format du jeton d'authentification invalide."
            )

        url = (
            f"{self._base_url}"
            f"/api/v1/internal/incidents/"
            f"{incident_id}/recipients"
        )

        try:
            return await self._http_client.get(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                },
                auth=None,
                timeout=10.0,
                follow_redirects=False,
            )

        except httpx.TimeoutException:
            raise RecipientClientError(
                "Délai de réponse Laravel dépassé."
            ) from None

        except httpx.HTTPError:
            raise RecipientClientError(
                "Impossible de contacter Laravel."
            ) from None