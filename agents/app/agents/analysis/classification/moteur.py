"""Moteur de classification de l'Agent 2 : diagnostic d'un cas connu, sans LLM."""

from dataclasses import dataclass

from ....catalogue.models import IncidentType
from ....contracts.event import Event
from ..filtrage.moteur import correspond
from .models import Diagnostic, FichierClassification


@dataclass(frozen=True)
class ResultatClassification:
    """Le diagnostic de la règle qui a correspondu, et d'où il vient."""

    diagnostic: Diagnostic
    source: str
    regle_id: str
    regle_version: int
    revision_fichier: int


def classifier(
    evenement: Event, type_incident: IncidentType, fichier: FichierClassification
) -> ResultatClassification | None:
    """Première règle qui correspond ; None si le cas est inconnu (le LLM prendra le relais)."""
    for regle in fichier.regles:
        types = regle.si.incident_types
        if types is not None and type_incident not in types:
            continue  # la cause de cette règle n'a pas de sens pour ce type d'incident
        if correspond(regle.si, evenement):
            return ResultatClassification(
                diagnostic=regle.alors,
                source=regle.source,
                regle_id=regle.id,
                regle_version=regle.version,
                revision_fichier=fichier.revision,
            )
    return None
