"""Tests des endpoints de collecte."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_gitlab_event_received():
    payload = {
        "object_kind": "pipeline",
        "object_attributes": {
            "id": 48213,
            "status": "failed",
        },
    }

    response = client.post("/ingest/gitlab", json=payload)

    assert response.status_code == 200
    assert response.json() == {
        "status": "received",
        "source": "gitlab",
    }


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
