"""Construire une action recommandée à partir d'une proposition (règles ou LLM).

La proposition ne donne que l'id, la cible et la justification. Le risque et le besoin
d'approbation viennent toujours du catalogue : le LLM ne peut pas les choisir.
"""

from ..catalogue.models import IncidentType
from ..contracts.analyse import RecommendedAction
from .models import CatalogueActions


class ActionRefusee(ValueError):
    """Proposition d'action refusée. Le message ne recopie jamais le texte proposé."""


def construire_action(
    catalogue: CatalogueActions,
    cibles_connues: frozenset[str],
    action_id: str,
    target: str,
    justification: str,
    incident_type: IncidentType,
) -> RecommendedAction:
    """Retourne l'action complétée par le catalogue, ou lève ActionRefusee."""
    action = catalogue.trouver(action_id)
    if action is None:
        raise ActionRefusee("action hors catalogue")
    if incident_type not in action.incident_types:
        raise ActionRefusee("action pas prévue pour ce type d'incident")
    if target not in cibles_connues:
        raise ActionRefusee("cible absente du catalogue des composants")
    return RecommendedAction(
        action_id=action.id,
        target=target,
        justification=justification,
        risk=action.risk,
        requires_approval=action.requires_approval,
    )
