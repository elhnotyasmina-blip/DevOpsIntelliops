"""Tests de l'identification des livraisons GitLab."""

import pytest
from starlette.datastructures import Headers

from app.security.delivery_identity import gitlab_delivery_key


@pytest.mark.parametrize(
    "headers",
    [
        {"webhook-id": "abc-123"},
        {"Idempotency-Key": "abc-123"},
        {
            "webhook-id": "abc-123",
            "Idempotency-Key": "abc-123",
        },
    ],
)
def test_valid_delivery_identity(
    headers: dict[str, str],
) -> None:
    assert gitlab_delivery_key(
        Headers(headers),
    ) == "delivery:abc-123"


def test_conflicting_delivery_identifiers() -> None:
    headers = Headers({
        "webhook-id": "abc-123",
        "Idempotency-Key": "xyz-456",
    })

    with pytest.raises(ValueError):
        gitlab_delivery_key(headers)


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "abc 123",
        "abc,123",
        "a" * 201,
        "abc\x00",
        "événement",
    ],
)
def test_invalid_delivery_identifier(value: str) -> None:
    headers = Headers({"webhook-id": value})

    with pytest.raises(ValueError):
        gitlab_delivery_key(headers)


def test_duplicate_delivery_header() -> None:
    headers = Headers(raw=[
        (b"webhook-id", b"abc-123"),
        (b"webhook-id", b"abc-123"),
    ])

    with pytest.raises(ValueError):
        gitlab_delivery_key(headers)


def test_missing_delivery_identifier() -> None:
    headers = Headers()

    first = gitlab_delivery_key(headers)
    second = gitlab_delivery_key(headers)

    assert first.startswith("generated:")
    assert second.startswith("generated:")
    assert first != second


def test_same_delivery_produces_same_key() -> None:
    headers = Headers({"webhook-id": "abc-123"})

    assert gitlab_delivery_key(headers) == gitlab_delivery_key(headers)


def test_event_uuid_is_not_delivery_identity() -> None:
    headers = Headers({
        "X-Gitlab-Event-UUID": "abc-123",
    })

    assert gitlab_delivery_key(headers).startswith("generated:")