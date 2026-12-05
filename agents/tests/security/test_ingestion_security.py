"""Tests du masquage et de la sélection des données d'ingestion."""

from copy import deepcopy
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import settings
from app.inbox_outbox.models import EnqueueResult
from app.main import app
from app.security.gitlab_sanitizer import sanitize_gitlab
from app.security.redaction import (
    SECRET_MASK,
    redact_with_metadata,
)

TEST_TOKEN = "test-webhook-token"  # noqa: S105
FAKE_VALUE = "fake-sensitive-value"


@pytest.fixture
def pipeline() -> dict[str, Any]:
    """Payload GitLab fictif pour les tests de sécurité."""
    return {
        "object_kind": "pipeline",
        "project": {
            "id": 123,
            "name": "backend",
        },
        "object_attributes": {
            "id": 456,
            "status": "failed",
            "ref": "main",
            "sha": "a" * 40,
            "finished_at": "2026-12-01T22:24:21Z",
            "duration": 16,
        },
    }


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Client HTTP avec authentification de test."""
    monkeypatch.setattr(
        settings,
        "gitlab_webhook_token",
        SecretStr(TEST_TOKEN),
    )

    return TestClient(
        app,
        headers={"X-Gitlab-Token": TEST_TOKEN},
    )

@pytest.fixture
def enqueue_mock(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Simule la persistance des livraisons dans l'Inbox."""
    repository = Mock(
        return_value=EnqueueResult(
            id=uuid4(),
            trace_id=uuid4(),
            created=True,
        ),
    )

    monkeypatch.setattr(
        "app.api.ingest.enqueue",
        repository,
    )

    return repository

# ============================================================
# 1. Masquage des secrets
# ============================================================


@pytest.mark.parametrize(
    "key",
    [
        "password",
        "DB_PASSWORD",
        "access_token",
        "private-token",
        "Authorization",
        "client_secret",
        "api_key",
        "credentials",
    ],
)
def test_sensitive_keys(key: str) -> None:
    cleaned, changed = redact_with_metadata(
        {key: FAKE_VALUE},
    )

    assert cleaned[key] == SECRET_MASK
    assert changed is True


def test_nested_secrets() -> None:
    payload = {
        "project": {
            "credentials": {
                "username": "user",
                "password": FAKE_VALUE,
            },
        },
        "items": [
            {"token": FAKE_VALUE},
            {"status": "failed"},
        ],
    }

    cleaned, changed = redact_with_metadata(payload)

    assert cleaned["project"]["credentials"] == SECRET_MASK
    assert cleaned["items"][0]["token"] == SECRET_MASK
    assert cleaned["items"][1]["status"] == "failed"
    assert changed is True


def test_gitlab_ci_variable() -> None:
    payload = {
        "variables": [
            {"key": "DB_PASSWORD", "value": FAKE_VALUE},
            {"key": "APP_ENV", "value": "test"},
        ],
    }

    cleaned, changed = redact_with_metadata(payload)

    assert cleaned["variables"][0]["value"] == SECRET_MASK
    assert cleaned["variables"][1]["value"] == "test"
    assert changed is True


@pytest.mark.parametrize(
    "message",
    [
        "token=fake-sensitive-value",
        'password="fake-sensitive-value"',
        "api_key: fake-sensitive-value",
        "Bearer fake-sensitive-value",
        "Bearer\tfake-sensitive-value",
        "glpat-" + "a" * 24,
        (
            "-----BEGIN PRIVATE KEY-----\n"
            "fake-sensitive-value\n"
            "-----END PRIVATE KEY-----"
        ),
    ],
)
def test_secrets_in_text(message: str) -> None:
    cleaned, changed = redact_with_metadata(
        {"message": message},
    )

    assert SECRET_MASK in cleaned["message"]
    assert FAKE_VALUE not in cleaned["message"]
    assert changed is True


def test_redaction_preserves_original() -> None:
    payload = {
        "nested": [{"password": FAKE_VALUE}],
    }

    original = deepcopy(payload)

    cleaned, changed = redact_with_metadata(payload)

    assert payload == original
    assert cleaned != original
    assert changed is True


def test_no_secret(
    pipeline: dict[str, Any],
) -> None:
    cleaned, changed = redact_with_metadata(pipeline)

    assert cleaned == pipeline
    assert changed is False


def test_already_masked_value() -> None:
    payload = {"password": SECRET_MASK}

    cleaned, changed = redact_with_metadata(payload)

    assert cleaned == payload
    assert changed is False


# ============================================================
# 2. Sélection des champs GitLab
# ============================================================


def test_unknown_fields_removed(
    pipeline: dict[str, Any],
) -> None:
    pipeline["unknown"] = FAKE_VALUE
    pipeline["project"]["description"] = FAKE_VALUE
    pipeline["object_attributes"]["variables"] = [
        {"key": "DB_PASSWORD", "value": FAKE_VALUE},
    ]
    pipeline["builds"] = [{"id": 789}]

    selected = sanitize_gitlab(pipeline)

    assert set(selected) == {
        "object_kind",
        "project",
        "object_attributes",
    }

    assert set(selected["project"]) == {"id", "name"}

    assert set(selected["object_attributes"]) == {
        "id",
        "status",
        "ref",
        "sha",
        "finished_at",
        "duration",
    }

    assert FAKE_VALUE not in str(selected)


def test_sanitizer_preserves_original(
    pipeline: dict[str, Any],
) -> None:
    pipeline["unknown"] = FAKE_VALUE
    original = deepcopy(pipeline)

    selected = sanitize_gitlab(pipeline)

    assert pipeline == original
    assert "unknown" not in selected


@pytest.mark.parametrize(
    "value",
    [True, -1, 0, "123", 1.5],
)
def test_invalid_identifier(
    pipeline: dict[str, Any],
    value: Any,
) -> None:
    pipeline["object_attributes"]["id"] = value

    selected = sanitize_gitlab(pipeline)

    assert selected["object_attributes"]["id"] is None


@pytest.mark.parametrize(
    "value",
    [
        {"unexpected": "object"},
        ["unexpected"],
        "a" * 257,
        "invalid\x00branch",
    ],
)
def test_invalid_optional_text(
    pipeline: dict[str, Any],
    value: Any,
) -> None:
    pipeline["object_attributes"]["ref"] = value

    selected = sanitize_gitlab(pipeline)

    assert selected["object_attributes"]["ref"] is None


@pytest.mark.parametrize(
    "value",
    [-1, True, "16", float("inf"), float("nan")],
)
def test_invalid_duration(
    pipeline: dict[str, Any],
    value: Any,
) -> None:
    pipeline["object_attributes"]["duration"] = value

    selected = sanitize_gitlab(pipeline)

    assert selected["object_attributes"]["duration"] is None


@pytest.mark.parametrize(
    "value",
    [
        "invalid",
        "2026-02-30T10:00:00Z",
        "2026-12-01T10:00:00",
        123,
        "2026-12-01\x0010:00:00Z",
        "0001-01-01T00:00:00+01:00",
        "9999-12-31T23:59:59-01:00",
    ],
)
def test_invalid_date_rejected(
    pipeline: dict[str, Any],
    value: Any,
) -> None:
    pipeline["object_attributes"]["finished_at"] = value

    with pytest.raises(ValueError):
        sanitize_gitlab(pipeline)


def test_missing_date_preserved(
    pipeline: dict[str, Any],
) -> None:
    del pipeline["object_attributes"]["finished_at"]

    selected = sanitize_gitlab(pipeline)

    assert selected["object_attributes"]["finished_at"] is None


def test_project_fallback_preserved(
    pipeline: dict[str, Any],
) -> None:
    pipeline["project"] = {}
    pipeline["project_id"] = 123
    pipeline["project_name"] = "backend"

    selected = sanitize_gitlab(pipeline)

    assert "id" not in selected["project"]
    assert "name" not in selected["project"]
    assert selected["project_id"] == 123
    assert selected["project_name"] == "backend"


def test_unsupported_event() -> None:
    with pytest.raises(ValueError):
        sanitize_gitlab({"object_kind": "push"})


def test_invalid_status(
    pipeline: dict[str, Any],
) -> None:
    pipeline["object_attributes"]["status"] = "unknown"

    with pytest.raises(ValueError):
        sanitize_gitlab(pipeline)



# ============================================================
# 3. Intégration HTTP
# ============================================================


def test_http_secret_redacted(
    client: TestClient,
    pipeline: dict[str, Any],
    enqueue_mock: Mock,
) -> None:
    pipeline["object_attributes"]["ref"] = (
        f"token={FAKE_VALUE}"
    )

    response = client.post(
        "/ingest/gitlab",
        json=pipeline,
    )

    assert response.status_code == 202

    enqueue_mock.assert_called_once()
    arguments = enqueue_mock.call_args.kwargs
    stored_payload = arguments["payload"]

    assert stored_payload["object_attributes"]["ref"] == (
        f"token={SECRET_MASK}"
    )
    assert arguments["secret_redacted"] is True
    assert FAKE_VALUE not in str(stored_payload)
    assert FAKE_VALUE not in response.text


def test_http_removed_secret_flag_preserved(
    client: TestClient,
    pipeline: dict[str, Any],
    enqueue_mock: Mock,
) -> None:
    pipeline["token"] = FAKE_VALUE

    response = client.post(
        "/ingest/gitlab",
        json=pipeline,
    )

    assert response.status_code == 202

    enqueue_mock.assert_called_once()
    arguments = enqueue_mock.call_args.kwargs
    stored_payload = arguments["payload"]

    assert arguments["secret_redacted"] is True
    assert "token" not in stored_payload
    assert FAKE_VALUE not in str(stored_payload)
    assert FAKE_VALUE not in response.text


def test_http_unknown_field_removed(
    client: TestClient,
    pipeline: dict[str, Any],
    enqueue_mock: Mock,
) -> None:
    pipeline["object_attributes"]["unexpected"] = FAKE_VALUE

    response = client.post(
        "/ingest/gitlab",
        json=pipeline,
    )

    assert response.status_code == 202

    enqueue_mock.assert_called_once()
    arguments = enqueue_mock.call_args.kwargs
    stored_payload = arguments["payload"]

    assert "unexpected" not in stored_payload["object_attributes"]
    assert arguments["secret_redacted"] is False
    assert FAKE_VALUE not in str(stored_payload)
    assert FAKE_VALUE not in response.text


def test_http_invalid_date_rejected(
    client: TestClient,
    pipeline: dict[str, Any],
    enqueue_mock: Mock,
) -> None:
    pipeline["object_attributes"]["finished_at"] = "invalid"

    response = client.post(
        "/ingest/gitlab",
        json=pipeline,
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid GitLab event"

    enqueue_mock.assert_not_called()


def test_http_missing_date_and_secret_redaction(
    client: TestClient,
    pipeline: dict[str, Any],
    enqueue_mock: Mock,
) -> None:
    del pipeline["object_attributes"]["finished_at"]
    pipeline["token"] = FAKE_VALUE

    response = client.post(
        "/ingest/gitlab",
        json=pipeline,
    )

    assert response.status_code == 202

    enqueue_mock.assert_called_once()
    arguments = enqueue_mock.call_args.kwargs
    stored_payload = arguments["payload"]

    assert stored_payload["object_attributes"]["finished_at"] is None
    assert arguments["secret_redacted"] is True
    assert arguments["received_at"].utcoffset() is not None
    assert "token" not in stored_payload
    assert FAKE_VALUE not in str(stored_payload)


def test_http_invalid_optional_field(
    client: TestClient,
    pipeline: dict[str, Any],
    enqueue_mock: Mock,
) -> None:
    pipeline["object_attributes"]["ref"] = {
        "unexpected": FAKE_VALUE,
    }

    response = client.post(
        "/ingest/gitlab",
        json=pipeline,
    )

    assert response.status_code == 202

    enqueue_mock.assert_called_once()
    arguments = enqueue_mock.call_args.kwargs
    stored_payload = arguments["payload"]

    assert stored_payload["object_attributes"]["ref"] is None
    assert FAKE_VALUE not in str(stored_payload)
    assert FAKE_VALUE not in response.text


def test_http_job_secret_redacted(
    client: TestClient,
    enqueue_mock: Mock,
) -> None:
    payload = {
        "object_kind": "build",
        "project_id": 123,
        "project_name": "backend",
        "build_id": 789,
        "pipeline_id": 456,
        "build_name": "unit-tests",
        "build_status": "failed",
        "build_failure_reason": f"password={FAKE_VALUE}",
        "build_finished_at": "2026-12-01 22:24:20 UTC",
    }

    response = client.post(
        "/ingest/gitlab",
        json=payload,
    )

    assert response.status_code == 202

    enqueue_mock.assert_called_once()
    arguments = enqueue_mock.call_args.kwargs
    stored_payload = arguments["payload"]

    assert stored_payload["build_failure_reason"] == (
        f"password={SECRET_MASK}"
    )
    assert arguments["secret_redacted"] is True
    assert FAKE_VALUE not in str(stored_payload)
    assert FAKE_VALUE not in response.text
