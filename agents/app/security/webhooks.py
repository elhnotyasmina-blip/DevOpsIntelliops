"""Vérification de l'expéditeur d'un webhook, avant toute lecture de l'événement.

Les outils (GitLab, SonarQube, Alertmanager...) ne savent pas demander un jeton Keycloak :
chacun prouve son identité avec son propre secret. Fermé par défaut : une source sans
secret valide est toujours refusée.

Les raisons d'un refus vont dans les logs, jamais dans la réponse. Ni le secret, ni la
signature, ni le contenu reçu n'y sont recopiés.
"""

import base64
import binascii
import hashlib
import hmac
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from enum import StrEnum
from pathlib import Path

from fastapi import HTTPException, Request

from app.config import settings
from app.contracts.event import Source

logger = logging.getLogger(__name__)

PREFIXE_CLE = "whsec_"
TAILLE_MIN_CLE = 24  # octets (recommandation Standard Webhooks)
TAILLE_MIN_SECRET = 32  # caractères
TOLERANCE_SECONDES = 300
# Secret actuel + ancien, le temps d'un remplacement
MAX_SECRETS = 2


class Methode(StrEnum):
    """Façon dont une source prouve son identité."""

    # https://www.standardwebhooks.com : GitLab (signing token) et scripts/send_webhook.py
    STANDARD_WEBHOOKS = "STANDARD_WEBHOOKS"
    # En-tête X-Sonar-Webhook-HMAC-SHA256
    SONARQUBE = "SONARQUBE"
    # En-tête Authorization: Bearer (Alertmanager, collecteurs de logs)
    BEARER = "BEARER"


METHODES: dict[Source, Methode] = {
    Source.GITLAB: Methode.STANDARD_WEBHOOKS,
    Source.JENKINS: Methode.STANDARD_WEBHOOKS,
    Source.TRIVY: Methode.STANDARD_WEBHOOKS,
    Source.ZAP: Methode.STANDARD_WEBHOOKS,
    Source.SONARQUBE: Methode.SONARQUBE,
    Source.PROMETHEUS: Methode.BEARER,
    Source.DOCKER: Methode.BEARER,
    Source.KUBERNETES: Methode.BEARER,
    Source.LINUX_LOGS: Methode.BEARER,
}


class WebhookRefuse(Exception):
    """Expéditeur non reconnu. Le message ne contient aucune valeur reçue."""


def lire_secrets(source: Source, dossier: Path) -> list[str]:
    """Secrets de la source (un par ligne), relus à chaque appel : pas de redémarrage."""
    try:
        contenu = (dossier / source.value.lower()).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as erreur:
        logger.error("Secret du webhook %s illisible (%s)", source.value, type(erreur).__name__)
        return []

    lignes = [ligne.strip() for ligne in contenu.splitlines()]
    return [ligne for ligne in lignes if ligne][:MAX_SECRETS]


def verifier_webhook(
    source: Source,
    entetes: Mapping[str, str],
    corps: bytes,
    secrets: list[str],
    maintenant: float,
) -> None:
    """Accepte l'expéditeur, ou lève WebhookRefuse."""
    methode = METHODES[source]

    if methode is Methode.STANDARD_WEBHOOKS:
        _verifier_standard(entetes, corps, secrets, maintenant)
    elif methode is Methode.SONARQUBE:
        _verifier_sonarqube(entetes, corps, secrets)
    else:
        _verifier_bearer(entetes, secrets)


def exiger_webhook(source: Source) -> Callable[[Request], Awaitable[None]]:
    """Dépendance FastAPI : répond 401 si l'expéditeur n'est pas la source attendue."""

    async def verifier(request: Request) -> None:
        secrets = lire_secrets(source, Path(settings.webhook_secrets_dir))
        try:
            verifier_webhook(source, request.headers, await request.body(), secrets, time.time())
        except WebhookRefuse as refus:
            logger.warning("Webhook %s refusé : %s", source.value, refus)
            raise HTTPException(status_code=401, detail="Webhook refused") from None

    return verifier


def _verifier_standard(
    entetes: Mapping[str, str],
    corps: bytes,
    secrets: list[str],
    maintenant: float,
) -> None:
    cles = [cle for cle in map(_decoder_cle, secrets) if cle is not None]
    if not cles:
        raise WebhookRefuse("aucun secret valide configuré")

    identifiant = entetes.get("webhook-id", "")
    horodatage = entetes.get("webhook-timestamp", "")
    recues = entetes.get("webhook-signature", "")
    if not identifiant or not horodatage or not recues:
        raise WebhookRefuse("signature absente")

    if not (horodatage.isascii() and horodatage.isdigit() and len(horodatage) <= 12):
        raise WebhookRefuse("horodatage invalide")
    # Un message capturé ne peut pas être renvoyé plus tard
    if abs(maintenant - int(horodatage)) > TOLERANCE_SECONDES:
        raise WebhookRefuse("message trop ancien ou horloge décalée")

    contenu = f"{identifiant}.{horodatage}.".encode() + corps
    attendues = [
        "v1," + base64.b64encode(hmac.digest(cle, contenu, hashlib.sha256)).decode()
        for cle in cles
    ]
    # L'en-tête peut porter plusieurs signatures, séparées par des espaces
    if not any(_egal(recue, attendue) for recue in recues.split() for attendue in attendues):
        raise WebhookRefuse("signature incorrecte")


def _verifier_sonarqube(entetes: Mapping[str, str], corps: bytes, secrets: list[str]) -> None:
    attendues = [
        hmac.digest(secret.encode(), corps, hashlib.sha256).hex()
        for secret in _secrets_assez_longs(secrets)
    ]
    recue = entetes.get("x-sonar-webhook-hmac-sha256", "")
    if not recue:
        raise WebhookRefuse("signature absente")
    if not any(_egal(recue, attendue) for attendue in attendues):
        raise WebhookRefuse("signature incorrecte")


def _verifier_bearer(entetes: Mapping[str, str], secrets: list[str]) -> None:
    attendus = _secrets_assez_longs(secrets)
    schema, _, recu = entetes.get("authorization", "").partition(" ")
    if schema.lower() != "bearer" or not recu:
        raise WebhookRefuse("jeton absent")
    if not any(_egal(recu, attendu) for attendu in attendus):
        raise WebhookRefuse("jeton incorrect")


def _secrets_assez_longs(secrets: list[str]) -> list[str]:
    valides = [secret for secret in secrets if len(secret) >= TAILLE_MIN_SECRET]
    if not valides:
        raise WebhookRefuse("aucun secret valide configuré")
    return valides


def _decoder_cle(secret: str) -> bytes | None:
    """Clé binaire d'un secret « whsec_<base64> », None s'il est mal formé ou trop court."""
    if not secret.startswith(PREFIXE_CLE):
        return None
    try:
        cle = base64.b64decode(secret.removeprefix(PREFIXE_CLE), validate=True)
    except (binascii.Error, ValueError):
        return None
    return cle if len(cle) >= TAILLE_MIN_CLE else None


def _egal(recu: str, attendu: str) -> bool:
    """Comparaison à temps constant (en octets : un en-tête peut contenir des accents)."""
    return hmac.compare_digest(recu.encode(), attendu.encode())
