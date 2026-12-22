"""Endpoints de collecte des événements DevSecOps."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.agents.extraction.adapters.base import CollectionContext
from app.agents.extraction.adapters.gitlab import GitLabAdapter
from app.contracts.event import Event, Source
from app.security.webhooks import exiger_webhook

router = APIRouter(prefix="/ingest", tags=["Ingestion"])

gitlab_adapter = GitLabAdapter()
verifier_gitlab = exiger_webhook(Source.GITLAB)


class IngestionResponse(BaseModel):
    """Résultat provisoire de la normalisation synchrone."""

    status: str
    source: str
    count: int
    events: list[Event]


@router.post(
    "/gitlab",
    response_model=IngestionResponse,
    dependencies=[Depends(verifier_gitlab)],
)
def receive_gitlab_event(
    payload: dict[str, Any],
) -> IngestionResponse:
    """Normalise un événement GitLab reçu par HTTP."""

    reception_id = uuid4()

    context = CollectionContext(
        collected_at=datetime.now(UTC),
        raw_ref=f"transient:{reception_id}",
        trace_id=str(reception_id),
    )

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
