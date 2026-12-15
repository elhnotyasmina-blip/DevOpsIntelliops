"""Masquage générique des données sensibles avant ingestion."""

import re
from typing import Any

SECRET_MASK = "[SECRET]"  # noqa: S105

SENSITIVE_KEYS = {
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "access_token",
    "refresh_token",
    "private_token",
    "private_key",
    "client_secret",
    "authorization",
    "credentials",
    "webhook_token",
}

SECRET_PATTERNS = [
    # Clés privées PEM
    re.compile(
        r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
        r"[\s\S]*?"
        r"-----END (?:[A-Z0-9]+ )*PRIVATE KEY-----"
    ),

    # Tokens GitLab
    re.compile(
        r"\bglpat-[a-zA-Z0-9_-]{20,}"
    ),

    # Tokens Bearer
    re.compile(
        r"(?i)(\bBearer[ \t]+)[a-zA-Z0-9._~+/=-]+"
    ),

    # Secrets dans les affectations textuelles
    re.compile(
        r"""(?i)(\b[\w-]*(?:password|passwd|token|secret|api[_-]?key)\s*[:=]\s*)"""
        r"""(?:"[^"]*"|'[^']*'|(?!\[SECRET\])[^\s,;]+)"""
    ),
]


def is_sensitive_key(key: str) -> bool:
    """Identifie les noms de champs potentiellement sensibles."""
    normalized = key.lower().replace("-", "_")

    return any(
        normalized == sensitive
        or normalized.endswith("_" + sensitive)
        for sensitive in SENSITIVE_KEYS
    )


def redact_text(text: str) -> str:
    """Masque les secrets reconnaissables dans une chaîne."""
    for pattern in SECRET_PATTERNS:
        if pattern.groups:
            text = pattern.sub(
                lambda match: match.group(1) + SECRET_MASK,
                text,
            )
        else:
            text = pattern.sub(SECRET_MASK, text)

    return text


def redact_secrets(data: Any) -> Any:
    """Masque récursivement les valeurs sensibles."""
    if isinstance(data, dict):
        result: dict[str, Any] = {}

        variable_name = data.get("key")

        sensitive_variable = (
            isinstance(variable_name, str)
            and is_sensitive_key(variable_name)
        )

        for key, value in data.items():
            if is_sensitive_key(key) or (
                key == "value" and sensitive_variable
            ):
                result[key] = SECRET_MASK
            else:
                result[key] = redact_secrets(value)

        return result

    if isinstance(data, list):
        return [redact_secrets(item) for item in data]

    if isinstance(data, str):
        return redact_text(data)

    return data


def redact_with_metadata(
    data: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Retourne le document assaini et un indicateur de masquage."""
    cleaned_data = redact_secrets(data)
    was_redacted = cleaned_data != data

    return cleaned_data, was_redacted
