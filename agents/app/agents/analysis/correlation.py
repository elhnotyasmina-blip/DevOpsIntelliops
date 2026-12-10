"""Corrélation : compter, rattacher à un incident ouvert, ou créer un incident."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID, uuid4

from ...catalogue.graphe import sont_lies
from ...contracts.analyse import Criticality
from ...contracts.event import Environment, Event

FENETRE = timedelta(minutes=30)
"""Écart maximal entre l'événement et le dernier événement de l'incident."""

DUREE_MAX = timedelta(hours=24)
"""Au-delà, l'incident n'accepte plus d'événement : on en ouvre un nouveau."""

MAX_EVENT_IDS = 10
"""Événements gardés par incident (les plus récents) : limite du champ event_ids de l'Analyse."""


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
    criticite: Criticality | None = None  # None tant que non calculée
    event_ids: list[UUID] = field(default_factory=list)  # les derniers, du plus ancien au récent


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


class DepotIncidents(Protocol):
    """Mémoire des incidents. En mémoire pour les tests, PostgreSQL au bloc 08."""

    def ouverts(self, environment: Environment) -> list[Incident]:
        """Les incidents de cet environnement (la fenêtre est vérifiée par choisir)."""
        ...

    def enregistrer(self, incident: Incident) -> None:
        """Crée ou met à jour l'incident."""
        ...

    def obtenir(self, incident_id: UUID) -> Incident:
        """L'incident de cet identifiant (KeyError s'il n'existe pas)."""
        ...


class DepotIncidentsMemoire:
    """Implémentation en mémoire (tests et développement)."""

    def __init__(self) -> None:
        self._incidents: dict[UUID, Incident] = {}

    def ouverts(self, environment: Environment) -> list[Incident]:
        return [i for i in self._incidents.values() if i.environment == environment]

    def enregistrer(self, incident: Incident) -> None:
        self._incidents[incident.id] = incident

    def obtenir(self, incident_id: UUID) -> Incident:
        return self._incidents[incident_id]


def correler(
    evenement: Event,
    empreinte: str,
    depot: DepotIncidents,
    voisins: dict[str, set[str]],
) -> tuple[Action, Incident]:
    """Applique la décision de choisir, puis enregistre l'incident."""
    action, incident = choisir(evenement, empreinte, depot.ouverts(evenement.environment), voisins)
    quand = evenement.timestamp
    if incident is None:
        incident = Incident(
            id=uuid4(),
            environment=evenement.environment,
            composants=set(),
            occurrences={},
            first_seen=quand,
            last_seen=quand,
        )
    incident.composants.add(evenement.component)
    incident.occurrences[empreinte] = incident.occurrences.get(empreinte, 0) + 1
    incident.event_ids = (incident.event_ids + [evenement.id])[-MAX_EVENT_IDS:]
    incident.first_seen = min(incident.first_seen, quand)
    incident.last_seen = max(incident.last_seen, quand)
    depot.enregistrer(incident)
    return action, incident
