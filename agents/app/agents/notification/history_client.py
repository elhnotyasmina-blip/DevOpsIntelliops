"""Client Laravel d'historisation des notifications (message F)."""

import re

import httpx

from app.agents.notification.history_contracts import NotificationHistory
from app.agents.notification.recipient_client import TokenProvider


class HistoryClientError(RuntimeError):
    """Erreur sécurisée lors de l'historisation d'une notification."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = False,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)

        self.retryable = retryable
        self.status_code = status_code


class LaravelHistoryClient:
    """Transmet les résultats finaux des notifications à Laravel."""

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

    async def send_history(
        self,
        history: NotificationHistory,
    ) -> int:
        """Transmet un message F final et retourne le statut HTTP."""

        if not isinstance(history, NotificationHistory):
            raise TypeError(
                "Un objet NotificationHistory est obligatoire."
            )

        token = await self._token_provider.get_token()

        response = await self._request(history, token)

        status_code = response.status_code

        # Nouveau message ou message déjà enregistré.
        if status_code in (200, 201):
            return status_code

        # Erreurs temporaires du backend.
        if 500 <= status_code <= 599:
            raise HistoryClientError(
                f"Laravel indisponible (HTTP {status_code}).",
                retryable=True,
                status_code=status_code,
            )

        # Erreurs d'authentification.
        if status_code in (401, 403):
            raise HistoryClientError(
                f"Accès Laravel refusé (HTTP {status_code}).",
                status_code=status_code,
            )

        # Même identifiant avec un contenu différent.
        if status_code == 409:
            raise HistoryClientError(
                "Conflit d'idempotence du message F.",
                status_code=status_code,
            )

        # Message refusé par la validation Laravel.
        if status_code == 422:
            raise HistoryClientError(
                "Message F invalide selon Laravel.",
                status_code=status_code,
            )

        # Toute réponse non prévue par le contrat.
        raise HistoryClientError(
            f"Réponse Laravel inattendue (HTTP {status_code}).",
            status_code=status_code,
        )

    async def _request(
        self,
        history: NotificationHistory,
        token: str,
    ) -> httpx.Response:
        """Effectue une requête POST authentifiée."""

        if re.fullmatch(
            r"[A-Za-z0-9._~+/-]+=*",
            token,
        ) is None:
            raise HistoryClientError(
                "Format du jeton d'authentification invalide."
            )

        url = (
            f"{self._base_url}"
            "/api/v1/internal/notifications"
        )

        try:
            return await self._http_client.post(
                url,
                json=history.model_dump(mode="json"),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                },
                auth=lambda request: request,
                timeout=10.0,
                follow_redirects=False,
            )

        except httpx.TimeoutException:
            raise HistoryClientError(
                "Délai de réponse Laravel dépassé.",
                retryable=True,
            ) from None

        except httpx.RequestError:
            raise HistoryClientError(
                "Impossible de contacter Laravel.",
                retryable=True,
            ) from None
