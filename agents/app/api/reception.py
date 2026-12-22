"""Webhooks des sources dont les messages ne sont pas encore normalisés.

L'expéditeur est vérifié comme pour GitLab, ce qui permet de configurer et de tester l'outil.
Le contenu n'est ni lu, ni conservé : la réponse le dit (« processed »: false).

Quand une source a son adapter : créer sa route dans app/api/ingest.py et la retirer d'ici.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.contracts.event import Source
from app.security.webhooks import exiger_webhook

router = APIRouter(prefix="/ingest", tags=["Ingestion"])

SOURCES_SANS_ADAPTER = (
    Source.JENKINS,
    Source.SONARQUBE,
    Source.TRIVY,
    Source.ZAP,
    Source.DOCKER,
    Source.KUBERNETES,
    Source.PROMETHEUS,
    Source.LINUX_LOGS,
)


class ReceptionResponse(BaseModel):
    """Expéditeur reconnu, message non traité."""

    status: str = "received"
    processed: bool = False


def recevoir() -> ReceptionResponse:
    """Accuse réception d'un message dont l'expéditeur est vérifié."""
    return ReceptionResponse()


for source in SOURCES_SANS_ADAPTER:
    nom = source.value.lower()
    router.add_api_route(
        f"/{nom}",
        recevoir,
        methods=["POST"],
        status_code=202,
        response_model=ReceptionResponse,
        dependencies=[Depends(exiger_webhook(source))],
        name=f"receive_{nom}_event",
    )
