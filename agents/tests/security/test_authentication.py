"""Tests unitaires des mécanismes d'authentification."""

import pytest
from pydantic import SecretStr

from app.security.authentication import verify_shared_token


@pytest.mark.parametrize(
    ("received", "expected", "result"),
    [
        ("test-token", "test-token", True),
        ("wrong-token", "test-token", False),
        (None, "test-token", False),
        ("test-token", None, False),
        (None, None, False),
        ("", "test-token", False),
        ("test-token", "", False),
        ("", "", False),
        ("TEST-TOKEN", "test-token", False),
        ("test-token ", "test-token", False),
        ("test-é", "test-é", True),
        ("test-é", "test-è", False),
    ],
)
def test_verify_shared_token(
    received: str | None,
    expected: str | None,
    result: bool,
) -> None:
    """Vérifie les différents cas d'authentification."""

    expected_secret = (
        SecretStr(expected) if expected is not None else None
    )

    assert verify_shared_token(
        received,
        expected_secret,
    ) is result
