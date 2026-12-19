"""Tests de l'identification des livraisons GitLab signées."""

import pytest
from starlette.datastructures import Headers

from app.security.delivery_identity import gitlab_delivery_key


@pytest.mark.parametrize(
    "value",
    ["abc-123", "msg_123", "gitlab:123", "a" * 200],
)
def test_valid_delivery_identity(value: str) -> None:
    headers = Headers({"webhook-id": value})

    assert gitlab_delivery_key(headers) == f"delivery:{value}"


def test_unsigned_idempotency_key_ignored() -> None:
    headers = Headers({
        "webhook-id": "abc-123",
        "Idempotency-Key": "xyz-456",
    })

    assert gitlab_delivery_key(headers) == "delivery:abc-123"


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
    with pytest.raises(ValueError):
        gitlab_delivery_key(Headers())


def test_same_delivery_produces_same_key() -> None:
    first_headers = Headers({"webhook-id": "abc-123"})
    second_headers = Headers({"webhook-id": "abc-123"})

    expected_key = "delivery:abc-123"

    assert gitlab_delivery_key(first_headers) == expected_key
    assert gitlab_delivery_key(second_headers) == expected_key


def test_event_uuid_is_not_delivery_identity() -> None:
    headers = Headers({
        "X-Gitlab-Event-UUID": "abc-123",
    })

    with pytest.raises(ValueError):
        gitlab_delivery_key(headers)


def test_idempotency_key_alone_refused() -> None:
    headers = Headers({
        "Idempotency-Key": "abc-123",
    })

    with pytest.raises(ValueError):
        gitlab_delivery_key(headers)
