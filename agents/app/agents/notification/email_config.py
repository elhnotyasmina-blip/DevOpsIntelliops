"""Configuration sécurisée du canal Email de l'Agent 3."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from email.errors import MessageError
from email.headerregistry import Address
from enum import StrEnum
from typing import Self

from pydantic import SecretStr

DEFAULT_SENDER = "intelliops@example.local"

MAILPIT_HOST = "mailpit"

MAILPIT_PORT = 1025

LOCAL_SMTP_HOSTS = frozenset({
    "mailpit",
    "localhost",
    "127.0.0.1",
})


class EmailConfigurationError(ValueError):
    """Erreur sécurisée de configuration SMTP."""


class EmailEnvironment(StrEnum):
    """Environnements pris en charge."""

    DEV = "dev"
    STAGING = "staging"
    PRODUCTION = "production"


def resolve_email_environment(
    environ: Mapping[str, str],
) -> EmailEnvironment:
    """Détermine l'environnement réel de déploiement."""

    deployment = environ.get(
        "INTELLIOPS_ENV",
        "",
    ).strip().lower()

    app_env = environ.get(
        "APP_ENV",
        "",
    ).strip().lower()

    dev_values = {
        "dev",
        "development",
        "local",
        "test",
    }

    production_values = {
        "prod",
        "production",
    }

    if deployment:
        if deployment in dev_values:
            if app_env and app_env not in dev_values:
                raise EmailConfigurationError(
                    "Configuration des environnements incohérente."
                )

            return EmailEnvironment.DEV

        if deployment == "staging":
            return EmailEnvironment.STAGING

        if deployment in production_values:
            if app_env and app_env not in production_values:
                raise EmailConfigurationError(
                    "Configuration des environnements incohérente."
                )

            return EmailEnvironment.PRODUCTION

        raise EmailConfigurationError(
            "INTELLIOPS_ENV contient une valeur non reconnue."
        )

    if not app_env or app_env in dev_values:
        return EmailEnvironment.DEV

    raise EmailConfigurationError(
        "INTELLIOPS_ENV est obligatoire pour distinguer "
        "le staging de la production."
    )

def validate_email_address(value: str) -> str:
    """Valide une adresse SMTP simple et protège les en-têtes."""

    if (
        not isinstance(value, str)
        or not value
        or not value.isascii()
        or any(
            character.isspace()
            or ord(character) < 32
            or ord(character) == 127
            for character in value
        )
    ):
        raise EmailConfigurationError(
            "L'adresse email est invalide."
        )

    try:
        address = Address(addr_spec=value)

    except (ValueError, MessageError):
        raise EmailConfigurationError(
            "L'adresse email est invalide."
        ) from None

    if (
        not address.username
        or not address.domain
        or address.addr_spec != value
    ):
        raise EmailConfigurationError(
            "L'adresse email est invalide."
        )

    return value


@dataclass(frozen=True, slots=True)
class EmailConfig:
    """Configuration SMTP immuable et validée."""

    environment: EmailEnvironment

    host: str

    port: int

    sender: str

    username: str | None = field(
        default=None,
        repr=False,
    )

    password: SecretStr | None = field(
        default=None,
        repr=False,
    )

    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        """Vérifie les invariants de sécurité SMTP."""

        if not isinstance(
            self.environment,
            EmailEnvironment,
        ):
            raise EmailConfigurationError(
                "L'environnement SMTP est invalide."
            )

        if (
            not isinstance(self.host, str)
            or re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9.-]*",
                self.host,
            ) is None
        ):
            raise EmailConfigurationError(
                "Le serveur SMTP est invalide."
            )

        if (
            isinstance(self.port, bool)
            or not isinstance(self.port, int)
            or not 1 <= self.port <= 65535
        ):
            raise EmailConfigurationError(
                "Le port SMTP est invalide."
            )

        validate_email_address(self.sender)

        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(
                self.timeout_seconds,
                (int, float),
            )
            or not 0 < self.timeout_seconds <= 120
        ):
            raise EmailConfigurationError(
                "Le timeout SMTP doit être compris "
                "entre 0 et 120 secondes."
            )

        if self.environment == EmailEnvironment.PRODUCTION:
            self._validate_production()

        else:
            self._validate_test_environment()

    def _validate_production(self) -> None:
        """Interdit les connexions SMTP non chiffrées en production."""

        if self.host.lower() in LOCAL_SMTP_HOSTS:
            raise EmailConfigurationError(
                "Un serveur SMTP réel est obligatoire en production."
            )

        if self.port not in (465, 587):
            raise EmailConfigurationError(
                "La production exige le port 465 ou 587."
            )

        if (
            not isinstance(self.username, str)
            or not self.username.strip()
        ):
            raise EmailConfigurationError(
                "SMTP_USERNAME est obligatoire en production."
            )

        if (
            not isinstance(self.password, SecretStr)
            or not self.password.get_secret_value().strip()
        ):
            raise EmailConfigurationError(
                "SMTP_PASSWORD est obligatoire en production."
            )

    def _validate_test_environment(self) -> None:
        """Empêche l'utilisation du serveur réel hors production."""

        if (
            self.username is not None
            or self.password is not None
        ):
            raise EmailConfigurationError(
                "Les identifiants SMTP réels sont interdits "
                "hors production."
            )

        if self.environment == EmailEnvironment.STAGING:
            if (
                self.host != MAILPIT_HOST
                or self.port != MAILPIT_PORT
            ):
                raise EmailConfigurationError(
                    "Le staging doit utiliser exclusivement Mailpit."
                )

        elif self.host.lower() not in LOCAL_SMTP_HOSTS:
            raise EmailConfigurationError(
                "Le développement doit utiliser un serveur SMTP local."
            )

        elif (
            self.host.lower() == MAILPIT_HOST
            and self.port != MAILPIT_PORT
        ):
            raise EmailConfigurationError(
                "Le service Mailpit doit utiliser le port 1025."
            )

    @property
    def use_tls(self) -> bool:
        """Active TLS implicite sur le port 465."""

        return (
            self.environment
            == EmailEnvironment.PRODUCTION
            and self.port == 465
        )

    @property
    def start_tls(self) -> bool:
        """Exige STARTTLS sur le port 587."""

        return (
            self.environment
            == EmailEnvironment.PRODUCTION
            and self.port == 587
        )

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> Self:
        """Construit la configuration depuis l'environnement."""

        env = (
            os.environ
            if environ is None
            else environ
        )

        environment = resolve_email_environment(env)

        # Le staging ignore les paramètres du serveur réel,
        # même si ceux-ci ont été transmis par erreur.
        if environment == EmailEnvironment.STAGING:
            return cls(
                environment=environment,
                host=MAILPIT_HOST,
                port=MAILPIT_PORT,
                sender=(
                    env.get("SMTP_FROM")
                    or DEFAULT_SENDER
                ),
            )

        # En développement, aucun identifiant SMTP réel
        # n'est récupéré.
        if environment == EmailEnvironment.DEV:
            return cls(
                environment=environment,
                host=env.get(
                    "SMTP_HOST",
                    MAILPIT_HOST,
                ).strip().lower(),
                port=cls._parse_port(
                    env.get(
                        "SMTP_PORT",
                        str(MAILPIT_PORT),
                    ),
                ),
                sender=(
                    env.get("SMTP_FROM")
                    or DEFAULT_SENDER
                ),
            )

        # Configuration de production.
        host = env.get(
            "SMTP_HOST",
            "",
        ).strip()

        sender = env.get(
            "SMTP_FROM",
            "",
        )

        username = env.get(
            "SMTP_USERNAME",
            "",
        ).strip()

        raw_password = env.get(
            "SMTP_PASSWORD",
            "",
        )

        if not host:
            raise EmailConfigurationError(
                "SMTP_HOST est obligatoire en production."
            )

        if not sender.strip():
            raise EmailConfigurationError(
                "SMTP_FROM est obligatoire en production."
            )

        return cls(
            environment=environment,
            host=host,
            port=cls._parse_port(
                env.get("SMTP_PORT", "587"),
            ),
            sender=sender,
            username=username,
            password=SecretStr(raw_password),
        )

    @staticmethod
    def _parse_port(value: str) -> int:
        """Convertit un port sans exposer sa valeur en cas d'erreur."""

        try:
            return int(value)

        except (TypeError, ValueError):
            raise EmailConfigurationError(
                "SMTP_PORT doit être un entier valide."
            ) from None