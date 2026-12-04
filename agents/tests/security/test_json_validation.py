"""Tests unitaires de la validation sécurisée du JSON."""

import json

import pytest

from app.security.json_validation import (
    InvalidJsonPayload,
    parse_json_object,
)

# ============================================================
# Documents JSON valides
# ============================================================


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (b"{}", {}),
        (b'{"status":"failed"}', {"status": "failed"}),
        (b'{"count":42}', {"count": 42}),
        (b'{"duration":12.5}', {"duration": 12.5}),
        (b'{"value":1e3}', {"value": 1000.0}),
        (b'{"active":true}', {"active": True}),
        (b'{"value":null}', {"value": None}),
        (b'{"items":[1,2,3]}', {"items": [1, 2, 3]}),
        (
            b'{"project":{"id":123}}',
            {"project": {"id": 123}},
        ),
        (
            '{"message":"Échec du pipeline"}'.encode(),
            {"message": "Échec du pipeline"},
        ),
        (
            b'{"message":"\\ud83d\\ude00"}',
            {"message": "\U0001f600"},
        ),
    ],
)
def test_valid_json_object(body, expected):
    assert parse_json_object(body) == expected


# ============================================================
# Syntaxe JSON invalide
# ============================================================


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"   ",
        b'{"status":',
        b'{"status":"failed",}',
        b"{'status':'failed'}",
        b'{"value":01}',
        b'{"value":true}{}',
    ],
)
def test_malformed_json(body: bytes):
    with pytest.raises(InvalidJsonPayload):
        parse_json_object(body)


# ============================================================
# Type de la racine
# ============================================================


@pytest.mark.parametrize(
    "body",
    [
        b"[]",
        b"[1,2,3]",
        b'"failed"',
        b"123",
        b"true",
        b"null",
    ],
)
def test_invalid_root_type(body: bytes):
    with pytest.raises(
        InvalidJsonPayload,
        match="JSON root must be an object",
    ):
        parse_json_object(body)


# ============================================================
# Clés dupliquées
# ============================================================


@pytest.mark.parametrize(
    "body",
    [
        b'{"status":"failed","status":"success"}',
        b'{"project":{"id":1,"id":2}}',
        b'{"items":[{"id":1,"id":2}]}',
        b'{"id":1,"\\u0069d":2}',
    ],
)
def test_duplicate_keys(body: bytes):
    with pytest.raises(
        InvalidJsonPayload,
        match="Duplicate JSON key",
    ):
        parse_json_object(body)


def test_same_key_in_distinct_objects():
    body = b'{"first":{"id":1},"second":{"id":2}}'

    assert parse_json_object(body) == {
        "first": {"id": 1},
        "second": {"id": 2},
    }


# ============================================================
# Nombres non finis
# ============================================================


@pytest.mark.parametrize(
    "body",
    [
        b'{"value":NaN}',
        b'{"value":Infinity}',
        b'{"value":-Infinity}',
        b'{"value":1e999}',
        b'{"value":-1e999}',
        b'{"items":[NaN]}',
    ],
)
def test_non_finite_numbers(body: bytes):
    with pytest.raises(InvalidJsonPayload):
        parse_json_object(body)


# ============================================================
# Encodage et Unicode
# ============================================================


@pytest.mark.parametrize(
    "body",
    [
        b'{"message":"\xff"}',
        '{"value":1}'.encode("utf-16"),
        '{"value":1}'.encode("utf-32"),
        b'{"message":"\\ud800"}',
        b'{"message":"\\udfff"}',
        b'{"\\ud800":"value"}',
    ],
)
def test_invalid_encoding_or_unicode(body: bytes):
    with pytest.raises(InvalidJsonPayload):
        parse_json_object(body)


# ============================================================
# Profondeur maximale
# ============================================================


def make_nested_object(depth: int) -> bytes:
    return (
        b'{"child":' * (depth - 1)
        + b"{}"
        + b"}" * (depth - 1)
    )


@pytest.mark.parametrize("depth", [1, 31, 32])
def test_valid_depth(depth: int):
    result = parse_json_object(
        make_nested_object(depth),
    )

    assert isinstance(result, dict)


@pytest.mark.parametrize("depth", [33, 100])
def test_excessive_depth(depth: int):
    with pytest.raises(
        InvalidJsonPayload,
        match="JSON nesting limit exceeded",
    ):
        parse_json_object(make_nested_object(depth))


def test_extreme_nesting():
    with pytest.raises(InvalidJsonPayload):
        parse_json_object(make_nested_object(10000))


def test_nested_arrays():
    body = b'{"items":[[[]]]}'

    with pytest.raises(
        InvalidJsonPayload,
        match="JSON nesting limit exceeded",
    ):
        parse_json_object(body, max_depth=3)


def test_custom_depth_limit():
    body = b'{"project":{"id":123}}'

    assert parse_json_object(body, max_depth=2) == {
        "project": {"id": 123},
    }


@pytest.mark.parametrize("max_depth", [0, -1])
def test_invalid_depth_configuration(max_depth: int):
    with pytest.raises(
        ValueError,
        match="JSON depth limit must be positive",
    ):
        parse_json_object(b"{}", max_depth=max_depth)


# ============================================================
# Confidentialité des erreurs
# ============================================================


def test_error_does_not_expose_payload():
    marker = "FAKE_SENSITIVE_VALUE_123"

    body = json.dumps(
        {"message": marker},
    ).encode("utf-8")[:-1]

    with pytest.raises(InvalidJsonPayload) as error:
        parse_json_object(body)

    assert marker not in str(error.value)
    assert str(error.value) == "Invalid JSON payload"
