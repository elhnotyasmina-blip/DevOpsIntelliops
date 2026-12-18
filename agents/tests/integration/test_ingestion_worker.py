"""Validation de la chaine d'ingestion et de normalisation."""

import json
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient

from app.agents.extraction.normalization import normalize_delivery
from app.contracts.event import Event, EventType, Source
from app.inbox_outbox.database import get_connection
from app.inbox_outbox.models import InboxRecord
from app.main import app
from app.worker import process_next
from tests.webhook_helpers import entetes_signes

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "extraction"
    / "fixtures"
    / "gitlab"
    / "pipeline_failed.json"
)


def test_gitlab_ingestion_to_normalized_event(
    gitlab_secret_dir: Path,
) -> None:
    capture = json.loads(
        FIXTURE_PATH.read_text(encoding="utf-8")
    )

    payload = capture["payload"]

    body = json.dumps(payload).encode("utf-8")
    headers = entetes_signes(body, identifiant="integration-pipeline-001")
    headers["Content-Type"] = "application/json"

    with TestClient(app) as client:
        response = client.post(
            "/ingest/gitlab",
            content=body,
            headers=headers,
        )

        duplicate = client.post(
            "/ingest/gitlab",
            content=body,
            headers=headers,
        )

    assert response.status_code == 202
    assert duplicate.status_code == 202

    accepted = response.json()
    repeated = duplicate.json()

    assert accepted["duplicate"] is False
    assert repeated["duplicate"] is True
    assert accepted["inbox_id"] == repeated["inbox_id"]
    assert accepted["trace_id"] == repeated["trace_id"]

    inbox_id = UUID(accepted["inbox_id"])

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT status, attempts
                FROM agents.inbox
                WHERE id = %s
                """,
                (inbox_id,),
            )
            assert cursor.fetchone() == ("PENDING", 0)

    events: list[Event] = []

    def processor(record: InboxRecord) -> None:
        events.extend(normalize_delivery(record))

    assert process_next(processor) is True
    assert len(events) == 1

    event = events[0]

    assert event.source == Source.GITLAB
    assert event.event_type == EventType.PIPELINE_FAILURE

    assert event.trace_id == accepted["trace_id"]
    assert event.raw_ref == f"inbox:{inbox_id}"

    assert event.payload["pipeline_id"] == 3140206476

    assert event.origin_id == (
        "gitlab:project:89687416:"
        "pipeline:3140206476:failed"
    )

    assert event.id == UUID(
        "d1040259-2693-5f52-8503-21e0292c0458"
    )

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT status, attempts, lock_token,
                       locked_until, processed_at
                FROM agents.inbox
                WHERE id = %s
                """,
                (inbox_id,),
            )
            row = cursor.fetchone()

    assert row is not None
    assert row[0] == "PROCESSED"
    assert row[1] == 1
    assert row[2] is None
    assert row[3] is None
    assert row[4] is not None

    assert process_next(processor) is False
    assert len(events) == 1
