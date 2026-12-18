"""Identification technique des livraisons signées."""

import re

from starlette.datastructures import Headers

DELIVERY_ID_PATTERN = re.compile(r"[A-Za-z0-9._:-]{1,200}")


def signed_delivery_key(headers: Headers) -> str:
    """Construit une clé à partir de l'identifiant signé."""

    values = headers.getlist("webhook-id")

    if len(values) != 1:
        raise ValueError("Missing or duplicate delivery identifier")

    delivery_id = values[0]

    if not DELIVERY_ID_PATTERN.fullmatch(delivery_id):
        raise ValueError("Invalid delivery identifier")

    return f"delivery:{delivery_id}"


def gitlab_delivery_key(headers: Headers) -> str:
    """Conserve l'interface existante pour GitLab."""
    return signed_delivery_key(headers)


def trivy_item_key(
    delivery_key: str,
    result_index: int,
    vulnerability_index: int,
) -> str:
    """Identifie une vulnérabilité dans une livraison Trivy."""

    if (
        type(result_index) is not int
        or type(vulnerability_index) is not int
        or result_index < 0
        or vulnerability_index < 0
    ):
        raise ValueError("Invalid Trivy item indices")

    key = (
        f"{delivery_key}:item:"
        f"{result_index}:{vulnerability_index}"
    )

    if len(key) > 256:
        raise ValueError("Trivy item key too long")

    return key
