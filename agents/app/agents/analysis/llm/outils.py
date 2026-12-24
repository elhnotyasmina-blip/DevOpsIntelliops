"""Les outils de lecture proposés au LLM pendant l'analyse.

Règles de sécurité :
- seules les actions READ du catalogue, permises pour le type d'incident, deviennent des
  outils ; une action WRITE n'est jamais proposée ;
- les outils n'ont aucun paramètre : le modèle choisit QUEL outil appeler, le code choisit
  SUR QUOI (le job, le conteneur ou l'image de l'événement). Un identifiant inventé ou
  injecté par un log est donc impossible ;
- tout résultat est masqué, neutralisé et placé entre balises, comme une donnée.
"""

from dataclasses import dataclass, field
from html import escape
from typing import Any, Protocol

from app.actions.models import CatalogueActions, Effect
from app.catalogue.models import IncidentType
from app.contracts.event import Event
from app.security.redaction import redact_text

AUCUNE_DONNEE = "aucune donnée disponible"


class LecteurDonnees(Protocol):
    """Ce qui lit vraiment les données (connecteur GitLab, Docker...) ou les simule."""

    def lire(self, action_id: str, evenement: Event) -> str: ...


@dataclass
class LecteurSimule:
    """Lecteur pour le développement et les tests : un texte fixe par action."""

    textes: dict[str, str] = field(default_factory=dict)

    def lire(self, action_id: str, evenement: Event) -> str:
        return self.textes.get(action_id, AUCUNE_DONNEE)


def outils_de_lecture(
    catalogue: CatalogueActions, type_incident: IncidentType
) -> list[dict[str, Any]]:
    """Les outils (format standard des API) : actions READ permises pour ce type, sans paramètre."""
    return [
        {
            "type": "function",
            "function": {
                "name": action.id,
                "description": action.description,
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        }
        for action in catalogue.actions
        if action.effect is Effect.READ and type_incident in action.incident_types
    ]


def resultat_outil(action_id: str, texte: str) -> str:
    """Le résultat renvoyé au modèle : masqué, neutralisé, entre balises <donnees>."""
    propre = escape(redact_text(texte), quote=False)
    return f'<donnees outil="{action_id}">\n{propre}\n</donnees>'
