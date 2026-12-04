"""Tests unitaires de la limitation de taille des requêtes."""

from typing import Any

import pytest
from fastapi import HTTPException, Request

from app.security.request_limits import read_bounded_body

MAX_BYTES = 16


def make_request(
    chunks: list[bytes],
    content_lengths: list[str] | None = None,
    *,
    disconnected: bool = False,
) -> Request:
    """Construit une requête ASGI simulée pour les tests."""

    headers = [
        (b"content-length", value.encode("latin-1"))
        for value in (content_lengths or [])
    ]

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/ingest/test",
        "headers": headers,
    }

    messages: list[dict[str, Any]] = [
        {
            "type": "http.request",
            "body": chunk,
            "more_body": True,
        }
        for chunk in chunks
    ]

    if disconnected:
        messages.append({"type": "http.disconnect"})
    else:
        messages.append(
            {
                "type": "http.request",
                "body": b"",
                "more_body": False,
            }
        )

    async def receive() -> dict[str, Any]:
        return messages.pop(0)

    return Request(scope, receive)


# ============================================================
# Requêtes acceptées
# ============================================================


@pytest.mark.parametrize(
    ("chunks", "content_lengths", "expected"),
    [
        ([b"hello"], ["5"], b"hello"),
        ([b"a" * 16], ["16"], b"a" * 16),
        ([b"hello"], None, b"hello"),
        ([b"hello", b"world"], ["10"], b"helloworld"),
        ([b"a" * 8, b"b" * 8], None, b"a" * 8 + b"b" * 8),
        ([], ["0"], b""),
        ([], None, b""),
        ([b"hello"], ["0005"], b"hello"),
    ],
)
async def test_valid_body(
    chunks: list[bytes],
    content_lengths: list[str] | None,
    expected: bytes,
):
    request = make_request(chunks, content_lengths)

    result = await read_bounded_body(request, MAX_BYTES)

    assert result == expected


# ============================================================
# Dépassement de la limite
# ============================================================


@pytest.mark.parametrize(
    "declared_length",
    ["17", "1000", "9" * 5000],
)
async def test_declared_length_too_large(declared_length: str):
    request = make_request([], [declared_length])

    with pytest.raises(HTTPException) as error:
        await read_bounded_body(request, MAX_BYTES)

    assert error.value.status_code == 413
    assert error.value.detail == "Request body too large"


@pytest.mark.parametrize(
    ("chunks", "content_lengths"),
    [
        ([b"a" * 17], None),
        ([b"a" * 8, b"b" * 9], None),
        ([b"a" * 17], ["10"]),
    ],
)
async def test_actual_body_too_large(
    chunks: list[bytes],
    content_lengths: list[str] | None,
):
    request = make_request(chunks, content_lengths)

    with pytest.raises(HTTPException) as error:
        await read_bounded_body(request, MAX_BYTES)

    assert error.value.status_code == 413
    assert error.value.detail == "Request body too large"


# ============================================================
# En-têtes invalides
# ============================================================


@pytest.mark.parametrize(
    "declared_length",
    ["", "-1", "+5", "abc", "1.5", " 5", "5 ", "5,5"],
)
async def test_invalid_content_length(declared_length: str):
    request = make_request([], [declared_length])

    with pytest.raises(HTTPException) as error:
        await read_bounded_body(request, MAX_BYTES)

    assert error.value.status_code == 400
    assert error.value.detail == "Invalid Content-Length"


@pytest.mark.parametrize(
    "content_lengths",
    [["5", "5"], ["5", "10"]],
)
async def test_duplicate_content_length(
    content_lengths: list[str],
):
    request = make_request([b"hello"], content_lengths)

    with pytest.raises(HTTPException) as error:
        await read_bounded_body(request, MAX_BYTES)

    assert error.value.status_code == 400
    assert error.value.detail == "Invalid Content-Length"


# ============================================================
# Corps incohérents ou incomplets
# ============================================================


@pytest.mark.parametrize(
    ("chunks", "declared_length"),
    [
        ([b"hello"], "10"),
        ([b"hello"], "3"),
        ([], "5"),
    ],
)
async def test_inconsistent_body_length(
    chunks: list[bytes],
    declared_length: str,
):
    request = make_request(chunks, [declared_length])

    with pytest.raises(HTTPException) as error:
        await read_bounded_body(request, MAX_BYTES)

    assert error.value.status_code == 400
    assert error.value.detail == "Invalid request body length"


async def test_client_disconnected():
    request = make_request(
        [b"hello"],
        ["10"],
        disconnected=True,
    )

    with pytest.raises(HTTPException) as error:
        await read_bounded_body(request, MAX_BYTES)

    assert error.value.status_code == 400
    assert error.value.detail == "Incomplete request body"


# ============================================================
# Configuration invalide
# ============================================================


@pytest.mark.parametrize("max_bytes", [0, -1])
async def test_invalid_size_limit(max_bytes: int):
    request = make_request([])

    with pytest.raises(
        ValueError,
        match="Body size limit must be positive",
    ):
        await read_bounded_body(request, max_bytes)
