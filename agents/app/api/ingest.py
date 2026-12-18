
"""Endpoints de collecte des événements DevSecOps."""

import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg import InterfaceError, OperationalError
from pydantic import BaseModel

from app.config import settings
from app.contracts.event import Source
from app.inbox_outbox.inbox import enqueue
from app.security.delivery_identity import gitlab_delivery_key
from app.security.gitlab_sanitizer import sanitize_gitlab
from app.security.json_validation import (
    InvalidJsonPayload,
    parse_json_object,
)
from app.security.redaction import redact_with_metadata
from app.security.request_limits import read_bounded_body
from app.security.webhooks import (
    WebhookRefuse,
    lire_secrets,
    verifier_webhook,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ingest", tags=["Ingestion"])


class IngestionResponse(BaseModel):
    """Confirmation de la réception durable d'une livraison."""

    status: str
    source: str
    inbox_id: UUID
    trace_id: UUID
    duplicate: bool


@router.post(
    "/gitlab",
    response_model=IngestionResponse,
    status_code=202,
)
async def receive_gitlab_event(
    request: Request,
) -> IngestionResponse:
    """Authentifie, assainit et persiste une livraison GitLab."""

    received_at = datetime.now(UTC)

    # 1. Vérification du type de contenu
    content_types = request.headers.getlist("Content-Type")

    if (
        len(content_types) != 1
        or content_types[0].split(";", 1)[0].strip().lower()
        != "application/json"
    ):
        raise HTTPException(
            status_code=415,
            detail="Unsupported media type",
        )

    # 2. Lecture bornée du corps HTTP
    body = await read_bounded_body(
        request,
        settings.ingestion_max_body_bytes,
    )

    # 3. Vérification des en-têtes signés
    signed_headers = (
        "webhook-id",
        "webhook-timestamp",
        "webhook-signature",
    )

    if any(
        len(request.headers.getlist(name)) != 1
        for name in signed_headers
    ):
        raise HTTPException(
            status_code=401,
            detail="Webhook refused",
        )

    # 4. Lecture des secrets de la source
    secrets = await run_in_threadpool(
        lire_secrets,
        Source.GITLAB,
        Path(settings.webhook_secrets_dir),
    )

    # 5. Authentification HMAC du corps brut
    try:
        verifier_webhook(
            Source.GITLAB,
            request.headers,
            body,
            secrets,
            time.time(),
        )
    except WebhookRefuse as refus:
        logger.warning("Webhook GitLab refusé : %s", refus)
        raise HTTPException(
            status_code=401,
            detail="Webhook refused",
        ) from None

    # 6. Identification de la livraison signée
    try:
        dedup_key = gitlab_delivery_key(request.headers)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid delivery identifier",
        ) from None

    # 7. Validation sécurisée du payload JSON
    try:
        payload = parse_json_object(body)
    except InvalidJsonPayload:
        raise HTTPException(
            status_code=422,
            detail="Invalid JSON payload",
        ) from None

    # 8. Masquage des secrets
    cleaned_payload, was_redacted = redact_with_metadata(payload)

    # 9. Sélection des champs GitLab autorisés
    try:
        payload = sanitize_gitlab(cleaned_payload)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid GitLab event",
        ) from None

    # 10. Persistance durable dans l'Inbox
    try:
        result = await run_in_threadpool(
            enqueue,
            source=Source.GITLAB,
            dedup_key=dedup_key,
            payload=payload,
            secret_redacted=was_redacted,
            received_at=received_at,
        )
    except (OperationalError, InterfaceError):
        raise HTTPException(
            status_code=503,
            detail="Inbox temporarily unavailable",
        ) from None

    # 11. Confirmation de réception durable
    return IngestionResponse(
        status="accepted",
        source="gitlab",
        inbox_id=result.id,
        trace_id=result.trace_id,
        duplicate=not result.created,
    )
