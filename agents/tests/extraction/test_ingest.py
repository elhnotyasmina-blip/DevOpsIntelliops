"""Tests des endpoints de collecte."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg import InterfaceError, OperationalError
from pydantic import SecretStr

from app.config import settings
from app.contracts.event import Source
from app.inbox_outbox.models import EnqueueResult
from app.main import app

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "gitlab"

# Secret fictif réservé aux tests.
TEST_TOKEN = "test-token"  # noqa: S105


@pytest.fixture(autouse=True)
def enqueue_mock(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Simule le repository PostgreSQL pour les tests HTTP."""
    repository = Mock(
        return_value=EnqueueResult(
            id=uuid4(),
            trace_id=uuid4(),
            created=True,
        ),
    )
    monkeypatch.setattr("app.api.ingest.enqueue", repository)
    return repository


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
# Tests de réception et de persistance des livraisons
# ============================================================


@pytest.mark.parametrize(
    ("filename", "kind"),
    [("pipeline_failed.json", "pipeline"), ("job_failed.json", "build")],
)
def test_gitlab_delivery_accepted(
    client: TestClient, enqueue_mock: Mock, filename: str, kind: str,
):
    response = client.post("/ingest/gitlab", json=load_payload(filename))
    assert response.status_code == 202
    result = enqueue_mock.return_value
    assert response.json() == {
        "status": "accepted",
        "source": "gitlab",
        "inbox_id": str(result.id),
        "trace_id": str(result.trace_id),
        "duplicate": False,
    }
    enqueue_mock.assert_called_once()
    arguments = enqueue_mock.call_args.kwargs
    assert arguments["source"] == Source.GITLAB
    assert arguments["payload"]["object_kind"] == kind
    assert arguments["received_at"].utcoffset() is not None
    assert arguments["dedup_key"].startswith("generated:")
    if kind == "pipeline":
        assert arguments["payload"]["object_attributes"]["id"] == 3140206476
    else:
        assert arguments["payload"]["build_id"] == 18547708466


def test_gitlab_successful_pipeline_accepted(client: TestClient, enqueue_mock: Mock):
    payload = load_payload("pipeline_failed.json")
    payload["object_attributes"]["status"] = "success"
    response = client.post("/ingest/gitlab", json=payload)
    assert response.status_code == 202
    enqueue_mock.assert_called_once()
    assert enqueue_mock.call_args.kwargs["payload"]["object_attributes"]["status"] == "success"


def test_gitlab_invalid_event_rejected(client: TestClient, enqueue_mock: Mock):
    response = client.post("/ingest/gitlab", json={"object_kind": "pipeline"})
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid GitLab event"}
    enqueue_mock.assert_not_called()


def test_gitlab_repeated_delivery(client: TestClient, enqueue_mock: Mock):
    inbox_id, trace_id = uuid4(), uuid4()
    enqueue_mock.side_effect = [
        EnqueueResult(id=inbox_id, trace_id=trace_id, created=True),
        EnqueueResult(id=inbox_id, trace_id=trace_id, created=False),
    ]
    payload = load_payload("pipeline_failed.json")
    headers = {"Idempotency-Key": "delivery-test-123"}
    first = client.post("/ingest/gitlab", json=payload, headers=headers)
    second = client.post("/ingest/gitlab", json=payload, headers=headers)
    assert first.status_code == second.status_code == 202
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True
    assert first.json()["inbox_id"] == second.json()["inbox_id"] == str(inbox_id)
    assert first.json()["trace_id"] == second.json()["trace_id"] == str(trace_id)
    assert enqueue_mock.call_count == 2
    for call in enqueue_mock.call_args_list:
        assert call.kwargs["dedup_key"] == "delivery:delivery-test-123"


def test_gitlab_missing_delivery_id(client: TestClient, enqueue_mock: Mock):
    payload = load_payload("pipeline_failed.json")
    first = client.post("/ingest/gitlab", json=payload)
    second = client.post("/ingest/gitlab", json=payload)
    assert first.status_code == second.status_code == 202
    assert enqueue_mock.call_count == 2
    first_key, second_key = [call.kwargs["dedup_key"] for call in enqueue_mock.call_args_list]
    assert first_key != second_key
    for key in (first_key, second_key):
        assert key.startswith("generated:")
        UUID(key.removeprefix("generated:"))


def test_gitlab_invalid_delivery_id(client: TestClient, enqueue_mock: Mock):
    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
        headers={"Idempotency-Key": "invalid identifier"},
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid delivery identifier"}
    enqueue_mock.assert_not_called()


@pytest.mark.parametrize("error", [OperationalError, InterfaceError])
def test_gitlab_inbox_unavailable(
    client: TestClient, enqueue_mock: Mock, error: type[Exception],
):
    enqueue_mock.side_effect = error("Database unavailable")
    response = client.post("/ingest/gitlab", json=load_payload("pipeline_failed.json"))
    assert response.status_code == 503
    assert response.json() == {"detail": "Inbox temporarily unavailable"}
    enqueue_mock.assert_called_once()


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

def test_gitlab_unauthorized_request_never_persisted(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """Vérifie qu'une requête refusée n'atteint pas le repository."""
    enqueue_mock = Mock(
        side_effect=AssertionError("Unexpected persistence"),
    )

    monkeypatch.setattr(
        "app.api.ingest.enqueue",
        enqueue_mock,
    )

    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
        headers={"X-Gitlab-Token": "wrong-token"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}

    enqueue_mock.assert_not_called()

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

    assert response.status_code == 202
    assert response.json()["status"] == "accepted"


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


def test_gitlab_oversized_body_never_persisted(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(
        settings,
        "ingestion_max_body_bytes",
        16,
    )

    enqueue_mock = Mock(
        side_effect=AssertionError("Unexpected persistence"),
    )

    monkeypatch.setattr(
        "app.api.ingest.enqueue",
        enqueue_mock,
    )

    response = client.post(
        "/ingest/gitlab",
        json=load_payload("pipeline_failed.json"),
    )

    assert response.status_code == 413
    enqueue_mock.assert_not_called()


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

    assert response.status_code == 202
    assert response.json()["status"] == "accepted"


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


def test_gitlab_invalid_json_never_persisted(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    enqueue_mock = Mock(
        side_effect=AssertionError("Unexpected persistence"),
    )

    monkeypatch.setattr(
        "app.api.ingest.enqueue",
        enqueue_mock,
    )

    response = client.post(
        "/ingest/gitlab",
        content=b'{"value":NaN}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    enqueue_mock.assert_not_called()
