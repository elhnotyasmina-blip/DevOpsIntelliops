"""Tests des endpoints de collecte."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.ingest import gitlab_adapter
from app.config import settings
from app.contracts.event import Event
from app.main import app

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "gitlab"

# Secret fictif réservé aux tests.
TEST_TOKEN = "test-token"  # noqa: S105


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    """Client HTTP authentifié pour les tests de collecte."""
    monkeypatch.setattr(
        settings,
        "gitlab_webhook_token",
        SecretStr(TEST_TOKEN),
    )

    with TestClient(
        app,
        headers={"X-Gitlab-Token": TEST_TOKEN},
    ) as test_client:
        yield test_client


def load_payload(filename: str) -> dict[str, Any]:
    """Charge le payload natif d'une capture GitLab assainie."""
    with (FIXTURES_DIR / filename).open(encoding="utf-8") as file:
        capture = json.load(file)

    return dict(capture["payload"])


# ============================================================
# Tests de normalisation existants
# ============================================================


def test_gitlab_pipeline_normalized(client: TestClient):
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


def test_gitlab_job_normalized(client: TestClient):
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


def test_gitlab_successful_pipeline_ignored(client: TestClient):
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


def test_gitlab_invalid_event_rejected(client: TestClient):
    response = client.post(
        "/ingest/gitlab",
        json={"object_kind": "pipeline"},
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Invalid GitLab event",
    }


def test_gitlab_repeated_event_stable_identity(client: TestClient):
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


def test_gitlab_missing_body(client: TestClient):
    response = client.post(
        "/ingest/gitlab",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid JSON payload"}


def test_gitlab_invalid_body_type(client: TestClient):
    response = client.post("/ingest/gitlab", json=["pipeline"])

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid JSON payload"}


def test_gitlab_malformed_json(client: TestClient):
    response = client.post(
        "/ingest/gitlab",
        content='{"object_kind":',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Invalid JSON payload",
    }


# ============================================================
# Tests de sécurité : authentification GitLab
# ============================================================


@pytest.mark.parametrize("configured_token", [None, ""])
def test_gitlab_server_token_unavailable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    configured_token: str | None,
):
    """Refuse les requêtes si le secret serveur est absent ou vide."""
    secret = (
        SecretStr(configured_token)
        if configured_token is not None
        else None
    )

    monkeypatch.setattr(settings, "gitlab_webhook_token", secret)

    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": "GitLab ingestion unavailable",
    }


def test_gitlab_missing_token(client: TestClient):
    """Refuse une requête sans en-tête d'authentification."""
    client.headers.pop("X-Gitlab-Token", None)

    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}


@pytest.mark.parametrize("received_token", ["wrong-token", ""])
def test_gitlab_invalid_token(
    client: TestClient,
    received_token: str,
):
    """Refuse un token incorrect ou vide."""
    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
        headers={"X-Gitlab-Token": received_token},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}


def test_gitlab_duplicate_token_headers(client: TestClient):
    """Refuse plusieurs en-têtes, même si les tokens sont valides."""
    client.headers.pop("X-Gitlab-Token", None)

    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
        headers=[
            ("X-Gitlab-Token", TEST_TOKEN),
            ("X-Gitlab-Token", TEST_TOKEN),
        ],
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}


def test_gitlab_authentication_before_body_reading(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """Vérifie que le corps n'est pas lu avant authentification."""
    body_mock = Mock(
        side_effect=AssertionError("Unexpected body reading"),
    )

    monkeypatch.setattr(
        "app.api.ingest.read_bounded_body",
        body_mock,
    )

    response = client.post(
        "/ingest/gitlab",
        content='{"object_kind":',
        headers={
            "Content-Type": "application/json",
            "X-Gitlab-Token": "wrong-token",
        },
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}

    body_mock.assert_not_called()

def test_gitlab_unauthorized_request_never_normalized(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """Vérifie qu'une requête refusée n'atteint pas l'adaptateur."""
    normalize_mock = Mock(
        side_effect=AssertionError("Unexpected normalization"),
    )

    monkeypatch.setattr(
        gitlab_adapter,
        "normalize",
        normalize_mock,
    )

    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
        headers={"X-Gitlab-Token": "wrong-token"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}

    normalize_mock.assert_not_called()

# ============================================================
# Tests de sécurité : limitation de taille HTTP
# ============================================================


def test_gitlab_oversized_body_rejected(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(
        settings,
        "ingestion_max_body_bytes",
        16,
    )

    response = client.post(
        "/ingest/gitlab",
        content=b"a" * 17,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json() == {
        "detail": "Request body too large",
    }


def test_gitlab_body_at_exact_limit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    payload = load_payload("pipeline_failed.json")
    body = json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(
        settings,
        "ingestion_max_body_bytes",
        len(body),
    )

    response = client.post(
        "/ingest/gitlab",
        content=body,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_gitlab_declared_length_too_large(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(
        settings,
        "ingestion_max_body_bytes",
        16,
    )

    response = client.post(
        "/ingest/gitlab",
        content=b"{}",
        headers={
            "Content-Type": "application/json",
            "Content-Length": "1000",
        },
    )

    assert response.status_code == 413
    assert response.json() == {
        "detail": "Request body too large",
    }


def test_gitlab_invalid_content_length(client: TestClient):
    response = client.post(
        "/ingest/gitlab",
        content=b"{}",
        headers={
            "Content-Type": "application/json",
            "Content-Length": "invalid",
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Invalid Content-Length",
    }


def test_gitlab_oversized_body_without_content_length(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(
        settings,
        "ingestion_max_body_bytes",
        16,
    )

    def chunks():
        yield b"a" * 8
        yield b"b" * 9

    response = client.post(
        "/ingest/gitlab",
        content=chunks(),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json() == {
        "detail": "Request body too large",
    }


def test_gitlab_oversized_body_never_normalized(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(
        settings,
        "ingestion_max_body_bytes",
        16,
    )

    normalize_mock = Mock(
        side_effect=AssertionError("Unexpected normalization"),
    )

    monkeypatch.setattr(
        gitlab_adapter,
        "normalize",
        normalize_mock,
    )

    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
    )

    assert response.status_code == 413
    normalize_mock.assert_not_called()


def test_gitlab_authentication_before_size_validation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(
        settings,
        "ingestion_max_body_bytes",
        16,
    )

    response = client.post(
        "/ingest/gitlab",
        content=b"a" * 17,
        headers={
            "Content-Type": "application/json",
            "X-Gitlab-Token": "wrong-token",
        },
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}


# ============================================================
# Tests de sécurité : validation JSON et type de contenu
# ============================================================


@pytest.mark.parametrize(
    "body",
    [
        b'{"status":"failed","status":"success"}',
        b'{"value":NaN}',
        b'{"value":Infinity}',
        b'{"value":1e999}',
        b'{"message":"\xff"}',
        b'{"message":"\\ud800"}',
        b'{"child":' * 32 + b"{}" + b"}" * 32,
        '{"value":1}'.encode("utf-16"),
    ],
)
def test_gitlab_insecure_json_rejected(
    client: TestClient,
    body: bytes,
):
    response = client.post(
        "/ingest/gitlab",
        content=body,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid JSON payload"}


@pytest.mark.parametrize(
    "content_type",
    [
        "text/plain",
        "application/xml",
        "application/x-www-form-urlencoded",
        "",
    ],
)
def test_gitlab_unsupported_media_type(
    client: TestClient,
    content_type: str,
):
    response = client.post(
        "/ingest/gitlab",
        content=b"{}",
        headers={"Content-Type": content_type},
    )

    assert response.status_code == 415
    assert response.json() == {"detail": "Unsupported media type"}


def test_gitlab_missing_content_type(client: TestClient):
    response = client.post(
        "/ingest/gitlab",
        content=b"{}",
    )

    assert response.status_code == 415
    assert response.json() == {"detail": "Unsupported media type"}


def test_gitlab_json_with_charset(client: TestClient):
    response = client.post(
        "/ingest/gitlab",
        content=json.dumps(
            load_payload("pipeline_failed.json"),
        ).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_gitlab_duplicate_content_type(client: TestClient):
    response = client.post(
        "/ingest/gitlab",
        content=b"{}",
        headers=[
            ("Content-Type", "application/json"),
            ("Content-Type", "text/plain"),
        ],
    )

    assert response.status_code == 415
    assert response.json() == {"detail": "Unsupported media type"}


def test_gitlab_invalid_json_never_normalized(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    normalize_mock = Mock(
        side_effect=AssertionError("Unexpected normalization"),
    )

    monkeypatch.setattr(
        gitlab_adapter,
        "normalize",
        normalize_mock,
    )

    response = client.post(
        "/ingest/gitlab",
        content=b'{"value":NaN}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    normalize_mock.assert_not_called()
