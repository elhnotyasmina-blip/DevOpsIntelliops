"""Mécanismes d'authentification des sources DevSecOps."""

from secrets import compare_digest

from pydantic import SecretStr


def verify_shared_token(
    received_token: str | None,
    expected_token: SecretStr | None,
) -> bool:
    """Vérifie un secret partagé sans comparaison directe."""

    if received_token is None or expected_token is None:
        return False

    expected_value = expected_token.get_secret_value()

    if not received_token or not expected_value:
        return False

    return compare_digest(
        received_token.encode("utf-8"),
        expected_value.encode("utf-8"),
    )
