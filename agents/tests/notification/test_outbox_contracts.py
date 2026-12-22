"""Tests des contrats techniques de l'Outbox Notification."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.agents.notification.history_contracts import NotificationHistory
from app.agents.notification.outbox_contracts import (
    OutboxEnqueueResult,
    OutboxErrorCode,
    OutboxRecord,
    OutboxStatus,
)


@pytest.fixture
def record_data() -> dict[str, Any]:
    """Construit les données d'un message Outbox valide."""

    now = datetime.now(UTC)

    history = NotificationHistory(
        id=uuid4(),
        incident_id=uuid4(),
        trace_id=str(uuid4()),
        user_id=12,
        channel="EMAIL",
        recipient="ahmed@exemple.local",
        subject="[HIGH] Incident détecté",
        message="NOTIFICATION_PAYLOAD_PRIVATE",
        status="SENT",
        attempts=2,
        sent_at=now,
    )

    return {
        "id": history.id,
        "payload": history,
        "status": OutboxStatus.PENDING,
        "attempts": 0,
        "created_at": now,
        "available_at": now,
        "updated_at": now,
    }


def make_processing(
    data: dict[str, Any],
) -> dict[str, Any]:
    """Construit un message réservé par un worker."""

    return {
        **data,
        "status": OutboxStatus.PROCESSING,
        "attempts": 1,
        "locked_until": (
            data["created_at"] + timedelta(seconds=60)
        ),
        "lock_token": uuid4(),
    }


# =========================================================
# 1. Création et sérialisation
# =========================================================


def test_valid_pending_record(record_data):
    record = OutboxRecord.model_validate(record_data)

    assert record.status == OutboxStatus.PENDING
    assert record.id == record.payload.id
    assert record.attempts == 0
    assert record.lock_token is None
    assert record.locked_until is None
    assert record.last_error is None
    assert record.last_http_status is None

    # Les tentatives du Message F restent indépendantes.
    assert record.payload.attempts == 2


def test_serialization_round_trip(record_data):
    record = OutboxRecord.model_validate(record_data)

    serialized = record.model_dump_json()

    restored = OutboxRecord.model_validate_json(serialized)

    assert restored == record


def test_payload_is_hidden_from_repr(record_data):
    record = OutboxRecord.model_validate(record_data)

    assert "NOTIFICATION_PAYLOAD_PRIVATE" not in repr(record)


# =========================================================
# 2. Réservation et verrouillage
# =========================================================


def test_valid_processing_record(record_data):
    record = OutboxRecord.model_validate(
        make_processing(record_data),
    )

    assert record.status == OutboxStatus.PROCESSING
    assert record.attempts == 1
    assert record.lock_token is not None
    assert record.locked_until is not None


@pytest.mark.parametrize(
    "field",
    ["lock_token", "locked_until"],
)
def test_processing_requires_complete_lock(
    record_data,
    field,
):
    data = make_processing(record_data)
    data[field] = None

    with pytest.raises(
        ValidationError,
        match="verrou complet",
    ):
        OutboxRecord.model_validate(data)


def test_processing_requires_attempt(record_data):
    data = make_processing(record_data)
    data["attempts"] = 0

    with pytest.raises(
        ValidationError,
        match="exige une tentative",
    ):
        OutboxRecord.model_validate(data)


@pytest.mark.parametrize(
    "status",
    [
        OutboxStatus.PENDING,
        OutboxStatus.RETRY,
        OutboxStatus.REJECTED,
        OutboxStatus.BLOCKED,
    ],
)
@pytest.mark.parametrize(
    "lock_field",
    ["lock_token", "locked_until"],
)
def test_only_processing_can_have_lock(
    record_data,
    status,
    lock_field,
):
    record_data["status"] = status

    if status != OutboxStatus.PENDING:
        record_data["attempts"] = 1
        record_data["last_error"] = (
            OutboxErrorCode.UNEXPECTED_RESPONSE
        )

    record_data[lock_field] = (
        uuid4()
        if lock_field == "lock_token"
        else datetime.now(UTC) + timedelta(seconds=60)
    )

    with pytest.raises(
        ValidationError,
        match="Seul un message PROCESSING",
    ):
        OutboxRecord.model_validate(record_data)


# =========================================================
# 3. États d'erreur
# =========================================================


@pytest.mark.parametrize(
    ("status", "error_code", "http_status"),
    [
        (
            OutboxStatus.RETRY,
            OutboxErrorCode.BACKEND_UNAVAILABLE,
            503,
        ),
        (
            OutboxStatus.RETRY,
            OutboxErrorCode.NETWORK_ERROR,
            None,
        ),
        (
            OutboxStatus.REJECTED,
            OutboxErrorCode.IDEMPOTENCY_CONFLICT,
            409,
        ),
        (
            OutboxStatus.BLOCKED,
            OutboxErrorCode.AUTHENTICATION_ERROR,
            401,
        ),
        (
            OutboxStatus.BLOCKED,
            OutboxErrorCode.AUTH_PROVIDER_ERROR,
            None,
        ),
    ],
)
def test_valid_error_record(
    record_data,
    status,
    error_code,
    http_status,
):
    record_data.update(
        status=status,
        attempts=1,
        last_error=error_code,
        last_http_status=http_status,
    )

    record = OutboxRecord.model_validate(record_data)

    assert record.status == status
    assert record.last_error == error_code
    assert record.last_http_status == http_status


def test_processing_can_preserve_previous_error(record_data):
    data = make_processing(record_data)

    data.update(
        attempts=2,
        last_error=OutboxErrorCode.BACKEND_UNAVAILABLE,
        last_http_status=503,
    )

    record = OutboxRecord.model_validate(data)

    assert record.status == OutboxStatus.PROCESSING
    assert record.attempts == 2
    assert record.last_http_status == 503


@pytest.mark.parametrize(
    "status",
    [
        OutboxStatus.RETRY,
        OutboxStatus.REJECTED,
        OutboxStatus.BLOCKED,
    ],
)
def test_error_status_requires_error_code(
    record_data,
    status,
):
    record_data.update(
        status=status,
        attempts=1,
        last_error=None,
    )

    with pytest.raises(
        ValidationError,
        match="exige un code d'erreur",
    ):
        OutboxRecord.model_validate(record_data)


def test_http_status_requires_error_code(record_data):
    record_data["last_http_status"] = 503

    with pytest.raises(
        ValidationError,
        match="exige un code d'erreur",
    ):
        OutboxRecord.model_validate(record_data)


# =========================================================
# 4. Validation du statut PENDING
# =========================================================


def test_pending_requires_zero_attempts(record_data):
    record_data["attempts"] = 1

    with pytest.raises(
        ValidationError,
        match="zéro tentative",
    ):
        OutboxRecord.model_validate(record_data)


def test_pending_cannot_have_error(record_data):
    record_data["last_error"] = (
        OutboxErrorCode.NETWORK_ERROR
    )

    with pytest.raises(
        ValidationError,
        match="ne doit pas contenir d'erreur",
    ):
        OutboxRecord.model_validate(record_data)


# =========================================================
# 5. Validation des identifiants et des dates
# =========================================================


def test_outbox_id_must_match_history_id(record_data):
    record_data["id"] = uuid4()

    with pytest.raises(
        ValidationError,
        match="doit correspondre au message F",
    ):
        OutboxRecord.model_validate(record_data)


def test_updated_at_cannot_precede_creation(record_data):
    record_data["updated_at"] = (
        record_data["created_at"] - timedelta(seconds=1)
    )

    with pytest.raises(
        ValidationError,
        match="date de mise à jour",
    ):
        OutboxRecord.model_validate(record_data)


@pytest.mark.parametrize(
    "field",
    [
        "created_at",
        "available_at",
        "updated_at",
        "locked_until",
    ],
)
def test_datetime_requires_timezone(record_data, field):
    record_data[field] = datetime(2026, 10, 5, 10, 30)

    with pytest.raises(ValidationError):
        OutboxRecord.model_validate(record_data)


# =========================================================
# 6. Validation des tentatives et réponses HTTP
# =========================================================


@pytest.mark.parametrize(
    "attempts",
    [-1, True, "1", 1.5],
)
def test_invalid_attempts(record_data, attempts):
    record_data["attempts"] = attempts

    with pytest.raises(ValidationError):
        OutboxRecord.model_validate(record_data)


@pytest.mark.parametrize(
    "http_status",
    [99, 600, True, "503"],
)
def test_invalid_http_status(record_data, http_status):
    record_data.update(
        status=OutboxStatus.RETRY,
        attempts=1,
        last_error=OutboxErrorCode.BACKEND_UNAVAILABLE,
        last_http_status=http_status,
    )

    with pytest.raises(ValidationError):
        OutboxRecord.model_validate(record_data)


# =========================================================
# 7. Validation stricte et immutabilité
# =========================================================


def test_unknown_status_is_rejected(record_data):
    record_data["status"] = "UNKNOWN"

    with pytest.raises(ValidationError):
        OutboxRecord.model_validate(record_data)


def test_unknown_error_code_is_rejected(record_data):
    record_data["last_error"] = "UNKNOWN_ERROR"

    with pytest.raises(ValidationError):
        OutboxRecord.model_validate(record_data)


def test_unknown_field_is_rejected(record_data):
    record_data["unexpected_field"] = "unknown"

    with pytest.raises(ValidationError):
        OutboxRecord.model_validate(record_data)


def test_record_is_immutable(record_data):
    record = OutboxRecord.model_validate(record_data)

    with pytest.raises(ValidationError):
        record.attempts = 5


# =========================================================
# 8. Résultat de l'insertion idempotente
# =========================================================


@pytest.mark.parametrize("created", [True, False])
def test_valid_enqueue_result(created):
    message_id = uuid4()

    result = OutboxEnqueueResult(
        id=message_id,
        created=created,
    )

    assert result.id == message_id
    assert result.created is created


@pytest.mark.parametrize("created", [0, 1, "true"])
def test_enqueue_created_must_be_boolean(created):
    with pytest.raises(ValidationError):
        OutboxEnqueueResult.model_validate(
            {
                "id": uuid4(),
                "created": created,
            },
        )


def test_enqueue_rejects_unknown_field():
    with pytest.raises(ValidationError):
        OutboxEnqueueResult.model_validate(
            {
                "id": uuid4(),
                "created": True,
                "unexpected_field": 1,
            },
        )


def test_enqueue_result_is_immutable():
    result = OutboxEnqueueResult(
        id=uuid4(),
        created=True,
    )

    with pytest.raises(ValidationError):
        result.created = False