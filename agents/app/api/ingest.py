"""Endpoints de collecte des événements DevSecOps."""

import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg import InterfaceError, OperationalError
from pydantic import BaseModel

from app.config import settings
from app.contracts.event import Source
from app.inbox_outbox.inbox import enqueue, enqueue_many
from app.security.delivery_identity import (
    gitlab_delivery_key,
    signed_delivery_key,
    trivy_item_key,
)
from app.security.gitlab_sanitizer import sanitize_gitlab
from app.security.json_validation import (
    InvalidJsonPayload,
    parse_json_object,
)
from app.security.redaction import redact_with_metadata
from app.security.request_limits import read_bounded_body
from app.security.trivy_sanitizer import sanitize_trivy
from app.security.webhooks import (
    WebhookRefuse,
    lire_secrets,
    verifier_webhook,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ingest", tags=["Ingestion"])


class IngestionResponse(BaseModel):
    """Confirmation de réception durable d'une livraison."""

    status: str
    source: str
    inbox_id: UUID
    trace_id: UUID
    duplicate: bool


class BatchIngestionResponse(BaseModel):
    """Confirmation de réception d'un rapport multiélément."""

    status: str
    source: str
    total: int
    created: int
    duplicates: int
    items: list[IngestionResponse]


async def prepare_signed_delivery(
    request: Request,
    source: Source,
) -> tuple[str, dict[str, Any], bool]:
    """Applique les protections communes aux sources HMAC."""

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

    body = await read_bounded_body(
        request,
        settings.ingestion_max_body_bytes,
    )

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

    secrets = await run_in_threadpool(
        lire_secrets,
        source,
        Path(settings.webhook_secrets_dir),
    )

    try:
        verifier_webhook(
            source,
            request.headers,
            body,
            secrets,
            time.time(),
        )
    except WebhookRefuse as refus:
        logger.warning(
            "Webhook %s refusé : %s",
            source.value,
            refus,
        )
        raise HTTPException(
            status_code=401,
            detail="Webhook refused",
        ) from None

    try:
        if source == Source.GITLAB:
            dedup_key = gitlab_delivery_key(request.headers)
        else:
            dedup_key = signed_delivery_key(request.headers)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid delivery identifier",
        ) from None

    try:
        payload = parse_json_object(body)
    except InvalidJsonPayload:
        raise HTTPException(
            status_code=422,
            detail="Invalid JSON payload",
        ) from None

    cleaned_payload, was_redacted = redact_with_metadata(
        payload,
    )

    return dedup_key, cleaned_payload, was_redacted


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

    dedup_key, cleaned_payload, was_redacted = (
        await prepare_signed_delivery(
            request,
            Source.GITLAB,
        )
    )

    try:
        payload = sanitize_gitlab(cleaned_payload)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid GitLab event",
        ) from None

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

    return IngestionResponse(
        status="accepted",
        source="gitlab",
        inbox_id=result.id,
        trace_id=result.trace_id,
        duplicate=not result.created,
    )


@router.post(
    "/trivy",
    response_model=BatchIngestionResponse,
    status_code=202,
)
async def receive_trivy_event(
    request: Request,
) -> BatchIngestionResponse:
    """Authentifie, découpe et persiste un rapport Trivy."""

    received_at = datetime.now(UTC)

    delivery_key, cleaned_payload, was_redacted = (
        await prepare_signed_delivery(
            request,
            Source.TRIVY,
        )
    )

    items: list[tuple[str, dict[str, Any]]] = []

    try:
        vulnerabilities = sanitize_trivy(cleaned_payload)

        for vulnerability in vulnerabilities:
            item_key = trivy_item_key(
                delivery_key,
                vulnerability["result_index"],
                vulnerability["vulnerability_index"],
            )

            items.append((
                item_key,
                {
                    **vulnerability,
                    "delivery_key": item_key,
                },
            ))

    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid Trivy report",
        ) from None

    try:
        results = await run_in_threadpool(
            enqueue_many,
            source=Source.TRIVY,
            items=items,
            secret_redacted=was_redacted,
            received_at=received_at,
        )
    except (OperationalError, InterfaceError):
        raise HTTPException(
            status_code=503,
            detail="Inbox temporarily unavailable",
        ) from None

    created = sum(result.created for result in results)

    return BatchIngestionResponse(
        status="accepted",
        source="trivy",
        total=len(results),
        created=created,
        duplicates=len(results) - created,
        items=[
            IngestionResponse(
                status="accepted",
                source="trivy",
                inbox_id=result.id,
                trace_id=result.trace_id,
                duplicate=not result.created,
            )
            for result in results
        ],
    )
