"""Endpoints de collecte des événements DevSecOps."""

import json
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.agents.extraction.adapters.base import CollectionContext
from app.agents.extraction.adapters.gitlab import GitLabAdapter
from app.config import settings
from app.contracts.event import Event
from app.security.authentication import verify_shared_token
from app.security.request_limits import read_bounded_body

router = APIRouter(prefix="/ingest", tags=["Ingestion"])

gitlab_adapter = GitLabAdapter()


class IngestionResponse(BaseModel):
    """Résultat provisoire de la normalisation synchrone."""

    status: str
    source: str
    count: int
    events: list[Event]


@router.post("/gitlab", response_model=IngestionResponse)
async def receive_gitlab_event(
    request: Request,
) -> IngestionResponse:
    """Authentifie et normalise un événement GitLab reçu par HTTP."""

    # 1. Vérification de la configuration serveur
    expected_token = settings.gitlab_webhook_token

    if expected_token is None or not expected_token.get_secret_value():
        raise HTTPException(
            status_code=503,
            detail="GitLab ingestion unavailable",
        )

    # 2. Authentification avant lecture du corps
    received_tokens = request.headers.getlist("X-Gitlab-Token")

    if len(received_tokens) != 1 or not verify_shared_token(
        received_tokens[0],
        expected_token,
    ):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized",
        )

    # 3. Lecture bornée du corps HTTP
    body = await read_bounded_body(
        request,
        settings.ingestion_max_body_bytes,
    )

    # 4. Décodage provisoire du payload JSON
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        raise HTTPException(
            status_code=422,
            detail="Invalid JSON payload",
        ) from None

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=422,
            detail="Invalid GitLab payload",
        )

    # 5. Construction du contexte de collecte
    reception_id = uuid4()

    context = CollectionContext(
        collected_at=datetime.now(UTC),
        raw_ref=f"transient:{reception_id}",
        trace_id=str(reception_id),
    )

    # 6. Normalisation de l'événement
    try:
        events = gitlab_adapter.normalize(payload, context)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid GitLab event",
        ) from None

    return IngestionResponse(
        status="normalized" if events else "ignored",
        source="gitlab",
        count=len(events),
        events=events,
    )
