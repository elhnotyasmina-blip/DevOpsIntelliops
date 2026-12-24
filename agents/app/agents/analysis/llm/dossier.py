"""Le dossier d'incident : ce que le code sait déjà, rassemblé et masqué avant le LLM.

Seul ce dossier part vers le modèle. Il ne contient que ce qui aide au diagnostic :
les résultats internes (empreinte, filtrage, route...) restent dans l'état du graphe.
"""

from dataclasses import dataclass
from datetime import datetime

from app.catalogue.models import IncidentType
from app.contracts.analyse import Criticality, CriticalityReason
from app.contracts.event import Environment, Event, Source
from app.security.redaction import redact_text

from ..correlation import Incident


@dataclass(frozen=True)
class Dossier:
    """Les faits connus sur un incident, sans secret."""

    type_incident: IncidentType
    criticite: Criticality
    raisons_criticite: tuple[str, ...]
    environnement: Environment
    source: Source
    composant: str
    message: str
    occurrences: int
    premier_evenement: datetime
    dernier_evenement: datetime


def construire_dossier(
    evenement: Event,
    type_incident: IncidentType,
    criticite: Criticality,
    raisons: tuple[CriticalityReason, ...],
    incident: Incident,
) -> Dossier:
    """Rassemble les faits de l'état et de l'incident, et masque le texte venu de l'extérieur."""
    return Dossier(
        type_incident=type_incident,
        criticite=criticite,
        raisons_criticite=tuple(raison.factor for raison in raisons),
        environnement=evenement.environment,
        source=evenement.source,
        composant=evenement.component,
        message=redact_text(
            evenement.message
        ),  # message de dernier evenement traité, masquage niveau 2 (fonction de l'Agent 1)
        occurrences=sum(incident.occurrences.values()),
        premier_evenement=incident.first_seen,
        dernier_evenement=incident.last_seen,
    )
