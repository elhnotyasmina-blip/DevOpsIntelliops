"""Empreinte d'un événement : même problème, même empreinte, malgré les valeurs variables."""

import hashlib
import re

from ...contracts.event import Event

# Valeurs significatives : elles distinguent deux problèmes, on ne les remplace jamais.
SIGNIFICATIVES = re.compile(r"CVE-\d{4}-\d{4,}|exit code \d+|(?:HTTP|status) \d{3}", re.IGNORECASE)

# Valeurs variables, de la plus précise à la plus générale (l'ordre compte).
VARIABLES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I),
        "<UUID>",
    ),
    (
        re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"),
        "<DATE>",
    ),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b"), "<IP>"),
    (re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{6,}\b"), "<ID>"),
    (re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?"), "<NUM>"),
)

MARQUE = "\x00"
"""Place réservée d'une valeur significative, sans chiffre : aucun joker ne peut la toucher."""

SEPARATEUR = "\x1f"
"""Caractère invisible entre les champs : « a|b » + « c » ne peut pas valoir « a » + « b|c »."""


def gabarit(message: str) -> str:
    """Le message sans ses valeurs variables (IP, identifiants, dates, nombres)."""
    gardees = SIGNIFICATIVES.findall(message)
    texte = SIGNIFICATIVES.sub(MARQUE, message)
    for motif, joker in VARIABLES:
        texte = motif.sub(joker, texte)
    for valeur in gardees:
        texte = texte.replace(MARQUE, valeur, 1)
    return " ".join(texte.split())


def calculer_empreinte(evenement: Event) -> str:
    """SHA-256 (64 caractères hexadécimaux) des champs qui identifient le problème."""
    champs = (
        evenement.source,
        evenement.environment,
        evenement.event_type,
        evenement.component,
        gabarit(evenement.message),
    )
    return hashlib.sha256(SEPARATEUR.join(champs).encode("utf-8")).hexdigest()
