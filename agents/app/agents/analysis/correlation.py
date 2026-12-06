"""Corrélation : compter, rattacher à un incident ouvert, ou créer un incident."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from ...catalogue.graphe import sont_lies
from ...contracts.event import Environment, Event

FENETRE = timedelta(minutes=30)
"""Écart maximal entre l'événement et le dernier événement de l'incident."""

DUREE_MAX = timedelta(hours=24)
"""Au-delà, l'incident n'accepte plus d'événement : on en ouvre un nouveau."""


class Action(StrEnum):
    """Ce que la corrélation décide pour un événement."""

    COMPTER = "COMPTER"  # même empreinte déjà dans l'incident : compteur + 1
    RATTACHER = "RATTACHER"  # problème lié : ajouté à l'incident
    CREER = "CREER"  # aucun incident ne convient


@dataclass
class Incident:
    """Incident ouvert, dans la mémoire de travail de l'Agent 2."""

    id: UUID
    environment: Environment
    composants: set[str]
    occurrences: dict[str, int]  # empreinte -> nombre d'événements
    first_seen: datetime
    last_seen: datetime


def accepte(incident: Incident, quand: datetime) -> bool:
    """Vrai si l'incident est encore ouvert à un événement arrivé à cette date."""
    return quand - incident.last_seen <= FENETRE and quand - incident.first_seen <= DUREE_MAX


def choisir(
    evenement: Event,
    empreinte: str,
    ouverts: Iterable[Incident],
    voisins: dict[str, set[str]],
) -> tuple[Action, Incident | None]:
    """Décide sans rien modifier. Le plus récent des incidents candidats gagne."""
    candidats = sorted(
        (
            i
            for i in ouverts
            if i.environment == evenement.environment and accepte(i, evenement.timestamp)
        ),
        key=lambda i: i.last_seen,
        reverse=True,
    )
    for incident in candidats:
        if empreinte in incident.occurrences:
            return Action.COMPTER, incident
    if evenement.environment is Environment.UNKNOWN:
        return Action.CREER, None
    for incident in candidats:
        if any(sont_lies(voisins, evenement.component, c) for c in incident.composants):
            return Action.RATTACHER, incident
    return Action.CREER, None
