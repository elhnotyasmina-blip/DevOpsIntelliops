"""Moteur de classification de l'Agent 2 : diagnostic d'un cas connu, sans LLM."""

from dataclasses import dataclass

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
    version_fichier: int


def classifier(evenement: Event, fichier: FichierClassification) -> ResultatClassification | None:
    """Première règle qui correspond ; None si le cas est inconnu (le LLM prendra le relais)."""
    for regle in fichier.regles:
        if correspond(regle.si, evenement):
            return ResultatClassification(
                diagnostic=regle.alors,
                source=regle.source,
                regle_id=regle.id,
                regle_version=regle.version,
                version_fichier=fichier.version,
            )
    return None
