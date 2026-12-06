"""Tests des endpoints de collecte."""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.contracts.event import Event
from app.main import app

client = TestClient(app)

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "gitlab"


def load_payload(filename: str) -> dict[str, Any]:
    """Charge le payload natif d'une capture GitLab assainie."""
    with (FIXTURES_DIR / filename).open(encoding="utf-8") as file:
        capture = json.load(file)

    return dict(capture["payload"])


def test_gitlab_pipeline_normalized():
    payload = load_payload("pipeline_failed.json")

    response = client.post("/ingest/gitlab", json=payload)

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "normalized"
    assert body["source"] == "gitlab"
    assert body["count"] == 1
    assert len(body["events"]) == 1

    event = Event.model_validate(body["events"][0])

    assert event.schema_version == "1.0"
    assert event.source == "GITLAB"
    assert event.event_type == "PIPELINE_FAILURE"
    assert event.severity == "UNKNOWN"
    assert event.source_status == "NEW"
    assert event.payload["pipeline_id"] == 3140206476
    assert str(event.id) == "d1040259-2693-5f52-8503-21e0292c0458"
    assert event.raw_ref.startswith("transient:")


def test_gitlab_job_normalized():
    payload = load_payload("job_failed.json")

    response = client.post("/ingest/gitlab", json=payload)

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "normalized"
    assert body["source"] == "gitlab"
    assert body["count"] == 1
    assert len(body["events"]) == 1

    event = Event.model_validate(body["events"][0])

    assert event.source == "GITLAB"
    assert event.event_type == "PIPELINE_FAILURE"
    assert event.payload["job_id"] == 18547708466
    assert event.payload["job_name"] == "unit_tests"
    assert event.payload["pipeline_id"] == 3140206476
    assert event.payload["failure_reason"] == "script_failure"
    assert str(event.id) == "5b596f38-5d81-568b-914c-8174ab0d7054"


def test_gitlab_successful_pipeline_ignored():
    payload = load_payload("pipeline_failed.json")
    payload["object_attributes"]["status"] = "success"

    response = client.post("/ingest/gitlab", json=payload)

    assert response.status_code == 200
    assert response.json() == {
        "status": "ignored",
        "source": "gitlab",
        "count": 0,
        "events": [],
    }


def test_gitlab_invalid_event_rejected():
    response = client.post(
        "/ingest/gitlab",
        json={"object_kind": "pipeline"},
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Invalid GitLab event",
    }


def test_gitlab_repeated_event_stable_identity():
    payload = load_payload("pipeline_failed.json")

    first_response = client.post("/ingest/gitlab", json=payload)
    second_response = client.post("/ingest/gitlab", json=payload)

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_event = first_response.json()["events"][0]
    second_event = second_response.json()["events"][0]

    assert first_event["id"] == second_event["id"]
    assert first_event["origin_id"] == second_event["origin_id"]
    assert first_event["timestamp"] == second_event["timestamp"]

    assert first_event["trace_id"] != second_event["trace_id"]
    assert first_event["raw_ref"] != second_event["raw_ref"]


def test_gitlab_missing_body():
    response = client.post("/ingest/gitlab")

    assert response.status_code == 422


def test_gitlab_invalid_body_type():
    response = client.post("/ingest/gitlab", json=["pipeline"])

    assert response.status_code == 422


def test_gitlab_malformed_json():
    response = client.post(
        "/ingest/gitlab",
        content='{"object_kind":',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
