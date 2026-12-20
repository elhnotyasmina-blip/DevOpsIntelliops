"""Tests du contrat des destinataires Laravel (message E)."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.agents.notification.recipient_contracts import (
    RecipientResponse,
)


@pytest.fixture
def payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "incident_id": str(uuid4()),
        "recipients": [
            {
                "user_id": 12,
                "email": "ahmed@exemple.local",
            }
        ],
    }


def test_valid_recipient_response(
    payload: dict[str, object],
) -> None:
    response = RecipientResponse.model_validate(payload)

    assert response.schema_version == "1.0"
    assert str(response.incident_id) == payload["incident_id"]
    assert len(response.recipients) == 1
    assert response.recipients[0].user_id == 12
    assert response.recipients[0].email == "ahmed@exemple.local"
    assert response.model_dump(mode="json") == payload


def test_empty_recipient_list_is_valid(
    payload: dict[str, object],
) -> None:
    payload["recipients"] = []

    response = RecipientResponse.model_validate(payload)

    assert response.recipients == ()


def test_duplicate_user_ids_are_rejected(
    payload: dict[str, object],
) -> None:
    payload["recipients"] = [
        {
            "user_id": 12,
            "email": "ahmed@exemple.local",
        },
        {
            "user_id": 12,
            "email": "service@exemple.local",
        },
    ]

    with pytest.raises(ValidationError):
        RecipientResponse.model_validate(payload)


def test_distinct_users_with_same_email(
    payload: dict[str, object],
) -> None:
    payload["recipients"] = [
        {
            "user_id": 12,
            "email": "service@exemple.local",
        },
        {
            "user_id": 13,
            "email": "service@exemple.local",
        },
    ]

    response = RecipientResponse.model_validate(payload)

    assert len(response.recipients) == 2
    assert response.recipients[0].user_id == 12
    assert response.recipients[1].user_id == 13


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": "2.0"},
        {"incident_id": "invalid-uuid"},
        {"recipients": None},
        {"unexpected_field": True},
    ],
)
def test_invalid_response_is_rejected(
    payload: dict[str, object],
    changes: dict[str, object],
) -> None:
    payload.update(changes)

    with pytest.raises(ValidationError):
        RecipientResponse.model_validate(payload)


@pytest.mark.parametrize(
    "field",
    ["schema_version", "incident_id", "recipients"],
)
def test_missing_required_response_field(
    payload: dict[str, object],
    field: str,
) -> None:
    del payload[field]

    with pytest.raises(ValidationError):
        RecipientResponse.model_validate(payload)


@pytest.mark.parametrize(
    "changes",
    [
        {"user_id": 0},
        {"user_id": -1},
        {"user_id": "12"},
        {"user_id": True},
        {"email": "invalid-email"},
        {"email": "ahmed @exemple.local"},
        {"email": "ahmed@exemple.local\r\n"},
        {"unexpected_field": True},
    ],
)
def test_invalid_recipient_is_rejected(
    payload: dict[str, object],
    changes: dict[str, object],
) -> None:
    recipient = {
        "user_id": 12,
        "email": "ahmed@exemple.local",
        **changes,
    }

    payload["recipients"] = [recipient]

    with pytest.raises(ValidationError):
        RecipientResponse.model_validate(payload)


@pytest.mark.parametrize("field", ["user_id", "email"])
def test_missing_required_recipient_field(
    payload: dict[str, object],
    field: str,
) -> None:
    recipient: dict[str, object] = {
        "user_id": 12,
        "email": "ahmed@exemple.local",
    }

    del recipient[field]
    payload["recipients"] = [recipient]

    with pytest.raises(ValidationError):
        RecipientResponse.model_validate(payload)
