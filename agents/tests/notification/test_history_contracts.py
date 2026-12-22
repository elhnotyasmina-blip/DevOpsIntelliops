"""Tests du contrat d'historisation Laravel (message F)."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.agents.notification.history_contracts import NotificationHistory


@pytest.fixture
def payload() -> dict[str, Any]:
    """Construit un message F valide."""

    return {
        "schema_version": "1.0",
        "id": uuid4(),
        "trace_id": str(uuid4()),
        "incident_id": uuid4(),
        "approval_id": None,
        "user_id": 12,
        "channel": "EMAIL",
        "recipient": "ahmed@exemple.local",
        "subject": "[HIGH] Incident détecté",
        "message": "Une anomalie a été détectée sur le backend.",
        "status": "SENT",
        "attempts": 2,
        "error": None,
        "sent_at": datetime(2026, 10, 5, 10, 3, 12, tzinfo=UTC),
    }


# =========================================================
# 1. Création et sérialisation
# =========================================================


def test_valid_history(payload):
    history = NotificationHistory.model_validate(payload)

    assert history.id == payload["id"]
    assert history.incident_id == payload["incident_id"]
    assert history.user_id == 12
    assert history.channel == "EMAIL"
    assert history.status == "SENT"
    assert history.attempts == 2


def test_json_serialization(payload):
    history = NotificationHistory.model_validate(payload)

    result = history.model_dump(mode="json")

    assert result["schema_version"] == "1.0"
    assert result["id"] == str(payload["id"])
    assert result["incident_id"] == str(payload["incident_id"])
    assert result["channel"] == "EMAIL"
    assert result["status"] == "SENT"
    assert isinstance(result["sent_at"], str)
    assert result["approval_id"] is None
    assert result["error"] is None
    assert set(result) == set(payload)


def test_json_round_trip(payload):
    history = NotificationHistory.model_validate(payload)

    restored = NotificationHistory.model_validate_json(
        history.model_dump_json()
    )

    assert restored == history


def test_notification_id_is_preserved(payload):
    first = NotificationHistory.model_validate(payload)
    second = NotificationHistory.model_validate(payload)

    assert first.id == second.id
    assert first.model_dump_json() == second.model_dump_json()


def test_approval_id_is_accepted(payload):
    approval_id = uuid4()
    payload["approval_id"] = approval_id

    history = NotificationHistory.model_validate(payload)

    assert history.approval_id == approval_id


# =========================================================
# 2. Validation des identifiants
# =========================================================


@pytest.mark.parametrize(
    "field",
    ["id", "incident_id", "approval_id"],
)
def test_invalid_uuid_is_rejected(payload, field):
    payload[field] = "invalid-uuid"

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


@pytest.mark.parametrize(
    "user_id",
    [0, -1, True, "12", 12.5],
)
def test_invalid_user_id_is_rejected(payload, user_id):
    payload["user_id"] = user_id

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


# =========================================================
# 3. Validation de la version et des champs
# =========================================================


def test_unsupported_schema_version(payload):
    payload["schema_version"] = "2.0"

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


def test_unknown_field_is_rejected(payload):
    payload["unexpected_field"] = "unknown"

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "incident_id",
        "trace_id",
        "user_id",
        "channel",
        "recipient",
        "subject",
        "message",
        "status",
        "attempts",
    ],
)
def test_required_field_is_missing(payload, field):
    del payload[field]

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


@pytest.mark.parametrize(
    "field",
    ["recipient", "trace_id", "subject", "message"],
)
@pytest.mark.parametrize("value", ["", "   "])
def test_blank_text_is_rejected(payload, field, value):
    payload[field] = value

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "length"),
    [
        ("subject", 201),
        ("message", 5001),
        ("trace_id", 101),
    ],
)
def test_text_length_limit(payload, field, length):
    payload[field] = "x" * length

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


# =========================================================
# 4. Validation des canaux
# =========================================================


@pytest.mark.parametrize(
    "channel",
    ["DASHBOARD", "EMAIL", "TEAMS"],
)
def test_supported_channel(payload, channel):
    payload["channel"] = channel

    history = NotificationHistory.model_validate(payload)

    assert history.channel == channel


@pytest.mark.parametrize(
    "channel",
    ["email", "dashboard", "SMS", "SLACK", "UNKNOWN"],
)
def test_unsupported_channel(payload, channel):
    payload["channel"] = channel

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


# =========================================================
# 5. Validation des statuts
# =========================================================


@pytest.mark.parametrize(
    "status",
    ["PENDING", "RETRYING", "ACKNOWLEDGED", "ESCALATED"],
)
def test_non_final_status_is_rejected(payload, status):
    payload["status"] = status

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


def test_fallback_sent_is_accepted(payload):
    payload["status"] = "FALLBACK_SENT"
    payload["channel"] = "DASHBOARD"

    history = NotificationHistory.model_validate(payload)

    assert history.status == "FALLBACK_SENT"
    assert history.channel == "DASHBOARD"


def test_failed_status_is_accepted(payload):
    payload.update(
        status="FAILED",
        attempts=3,
        error="Échec de livraison.",
        sent_at=None,
    )

    history = NotificationHistory.model_validate(payload)

    assert history.status == "FAILED"
    assert history.error == "Échec de livraison."
    assert history.sent_at is None


@pytest.mark.parametrize("error", [None, "", "   "])
def test_failed_status_requires_error(payload, error):
    payload.update(
        status="FAILED",
        error=error,
        sent_at=None,
    )

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


# =========================================================
# 6. Validation des tentatives
# =========================================================


@pytest.mark.parametrize(
    "attempts",
    [-1, 4, True, "2", 1.5],
)
def test_invalid_attempts(payload, attempts):
    payload["attempts"] = attempts

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


def test_three_attempts_are_accepted(payload):
    payload["attempts"] = 3

    history = NotificationHistory.model_validate(payload)

    assert history.attempts == 3


def test_failed_without_attempts_is_accepted(payload):
    payload.update(
        status="FAILED",
        attempts=0,
        error="Canal non configuré.",
        sent_at=None,
    )

    history = NotificationHistory.model_validate(payload)

    assert history.attempts == 0


@pytest.mark.parametrize(
    "status",
    ["SENT", "FALLBACK_SENT"],
)
def test_success_requires_attempts(payload, status):
    payload["status"] = status
    payload["attempts"] = 0

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


# =========================================================
# 7. Validation de la date d'envoi
# =========================================================


@pytest.mark.parametrize(
    "status",
    ["SENT", "FALLBACK_SENT"],
)
def test_success_requires_sent_at(payload, status):
    payload["status"] = status
    payload["sent_at"] = None

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


def test_timezone_is_required(payload):
    payload["sent_at"] = datetime(2026, 10, 5, 10, 3, 12)

    with pytest.raises(ValidationError):
        NotificationHistory.model_validate(payload)


# =========================================================
# 8. Immutabilité et sécurité des erreurs
# =========================================================


def test_history_is_immutable(payload):
    history = NotificationHistory.model_validate(payload)

    with pytest.raises(ValidationError):
        history.status = "FAILED"


def test_validation_error_hides_input(payload):
    sensitive_value = "PRIVATE_TEST_SECRET_123"
    payload["channel"] = sensitive_value

    with pytest.raises(ValidationError) as exc:
        NotificationHistory.model_validate(payload)

    assert sensitive_value not in str(exc.value)
