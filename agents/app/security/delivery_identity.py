"""Identification technique des livraisons GitLab."""

import re
from uuid import uuid4

from starlette.datastructures import Headers

DELIVERY_ID_PATTERN = re.compile(r"[A-Za-z0-9._:-]{1,200}")


def _read_delivery_id(
    headers: Headers,
    name: str,
) -> str | None:
    """Lit et valide un identifiant de livraison."""

    values = headers.getlist(name)

    if not values:
        return None

    if len(values) != 1:
        raise ValueError("Duplicate delivery identifier")

    value = values[0]

    if not DELIVERY_ID_PATTERN.fullmatch(value):
        raise ValueError("Invalid delivery identifier")

    return value


def gitlab_delivery_key(headers: Headers) -> str:
    """Construit la clé d'idempotence technique GitLab."""

    webhook_id = _read_delivery_id(headers, "webhook-id")
    idempotency_key = _read_delivery_id(headers, "Idempotency-Key")

    if (
        webhook_id is not None
        and idempotency_key is not None
        and webhook_id != idempotency_key
    ):
        raise ValueError("Conflicting delivery identifiers")

    delivery_id = webhook_id or idempotency_key

    if delivery_id is not None:
        return f"delivery:{delivery_id}"

    return f"generated:{uuid4()}"