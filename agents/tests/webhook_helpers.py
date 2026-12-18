"""Utilitaires de signature Standard Webhooks réservés aux tests."""
import base64
import hashlib
import hmac
import time
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

TEST_KEY = b"k" * 32
OTHER_KEY = b"a" * 32


def secret_de(cle: bytes = TEST_KEY) -> str:
    """Encode une clé de test au format Standard Webhooks."""
    return "whsec_" + base64.b64encode(cle).decode("ascii")


def signer(
    corps: bytes,
    horodatage: int,
    cle: bytes = TEST_KEY,
    identifiant: str = "msg_1",
) -> str:
    """Calcule la signature HMAC du corps brut."""
    contenu = f"{identifiant}.{horodatage}.".encode() + corps
    signature = hmac.digest(cle, contenu, hashlib.sha256)

    return "v1," + base64.b64encode(signature).decode("ascii")


def entetes_signes(
    corps: bytes,
    horodatage: int | None = None,
    cle: bytes = TEST_KEY,
    identifiant: str | None = None,
) -> dict[str, str]:
    """Construit les en-têtes d'une livraison signée."""
    if horodatage is None:
        horodatage = int(time.time())

    if identifiant is None:
        identifiant = f"msg_{uuid4().hex}"

    return {
        "webhook-id": identifiant,
        "webhook-timestamp": str(horodatage),
        "webhook-signature": signer(
            corps,
            horodatage,
            cle,
            identifiant,
        ),
    }


class SignedTestClient(TestClient):
    """Client HTTP signant automatiquement les livraisons GitLab."""

    def send(
        self,
        request: httpx.Request,
        **kwargs,
    ) -> httpx.Response:
        if request.url.path == "/ingest/gitlab":
            body = request.read()

            headers = entetes_signes(
                body,
                identifiant=request.headers.get("webhook-id"),
            )

            for name, value in headers.items():
                if name not in request.headers:
                    request.headers[name] = value

        return super().send(request, **kwargs)
