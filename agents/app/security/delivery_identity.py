
"""Identification technique des livraisons signées."""

import re

from starlette.datastructures import Headers

DELIVERY_ID_PATTERN = re.compile(r"[A-Za-z0-9._:-]{1,200}")


def gitlab_delivery_key(headers: Headers) -> str:
    """Construit la clé d'idempotence à partir de l'identifiant signé."""

    values = headers.getlist("webhook-id")

    if len(values) != 1:
        raise ValueError("Missing or duplicate delivery identifier")

    delivery_id = values[0]

    if not DELIVERY_ID_PATTERN.fullmatch(delivery_id):
        raise ValueError("Invalid delivery identifier")

    return f"delivery:{delivery_id}"
