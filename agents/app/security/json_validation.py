"""Validation sécurisée des documents JSON entrants."""

import json
import math
from typing import Any

DEFAULT_MAX_DEPTH = 32


class InvalidJsonPayload(ValueError):
    """Document JSON non conforme à la politique d'ingestion."""


def _reject_duplicate_keys(
    pairs: list[tuple[str, Any]],
) -> dict[str, Any]:
    """Refuse les clés dupliquées dans un objet JSON."""
    result: dict[str, Any] = {}

    for key, value in pairs:
        if key in result:
            raise InvalidJsonPayload("Duplicate JSON key")

        result[key] = value

    return result


def _reject_constant(value: str) -> Any:
    """Refuse NaN, Infinity et -Infinity."""
    raise InvalidJsonPayload("Invalid JSON numeric constant")


def _parse_finite_float(value: str) -> float:
    """Refuse les nombres produisant une valeur non finie."""
    number = float(value)

    if not math.isfinite(number):
        raise InvalidJsonPayload("Non-finite JSON number")

    return number


def _validate_unicode(value: str) -> None:
    """Vérifie que la chaîne est représentable en UTF-8."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise InvalidJsonPayload(
            "Invalid Unicode string",
        ) from None


def _validate_structure(
    payload: dict[str, Any],
    max_depth: int,
) -> None:
    """Contrôle la profondeur et les chaînes sans récursion."""
    stack: list[tuple[Any, int]] = [(payload, 1)]

    while stack:
        value, depth = stack.pop()

        if isinstance(value, dict):
            if depth > max_depth:
                raise InvalidJsonPayload(
                    "JSON nesting limit exceeded",
                )

            for key, child in value.items():
                _validate_unicode(key)
                stack.append((child, depth + 1))

        elif isinstance(value, list):
            if depth > max_depth:
                raise InvalidJsonPayload(
                    "JSON nesting limit exceeded",
                )

            for child in value:
                stack.append((child, depth + 1))

        elif isinstance(value, str):
            _validate_unicode(value)


def parse_json_object(
    body: bytes,
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> dict[str, Any]:
    """Décode et valide un objet JSON reçu par le service."""

    if max_depth <= 0:
        raise ValueError("JSON depth limit must be positive")

    try:
        text = body.decode("utf-8", errors="strict")

        payload = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_constant,
            parse_float=_parse_finite_float,
        )

    except InvalidJsonPayload:
        raise

    except (ValueError, RecursionError):
        raise InvalidJsonPayload(
            "Invalid JSON payload",
        ) from None

    if not isinstance(payload, dict):
        raise InvalidJsonPayload(
            "JSON root must be an object",
        )

    _validate_structure(payload, max_depth)

    return payload
