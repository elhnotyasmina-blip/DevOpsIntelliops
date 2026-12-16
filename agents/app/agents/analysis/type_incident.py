"""Type d'incident (sorte d'incident), champ obligatoire de l'analyse.

Le backend en déduit le rôle responsable (RBAC) et les destinataires :
l'agent 2 ne choisit personne.
Règle : docs/contrat-echange.md, section 8.
"""

from app.catalogue.models import Component, IncidentType
from app.contracts.event import EventType

# Types d'événement qui décident seuls, quel que soit le composant.
TYPE_PAR_EVENEMENT: dict[EventType, IncidentType] = {
    EventType.PIPELINE_FAILURE: IncidentType.PIPELINE,
    EventType.VULNERABILITY: IncidentType.VULNERABILITY,
    EventType.SECURITY_FINDING: IncidentType.VULNERABILITY,
}


def determiner_type(event_type: EventType, composant: Component | None) -> IncidentType:
    """Type d'événement d'abord, puis type du composant.

    INFRASTRUCTURE si le composant est inconnu (None).
    """
    if event_type in TYPE_PAR_EVENEMENT:
        return TYPE_PAR_EVENEMENT[event_type]
    if composant is None:
        return IncidentType.INFRASTRUCTURE
    return composant.incident_type
