"""Ce que le LLM doit rendre : le schéma de sortie du diagnostic.

Le schéma envoyé au modèle ne contient que des types et une liste fermée d'actions,
car le mode strict des fournisseurs n'accepte qu'une partie de JSON Schema. Les règles
métier (nombre de preuves, longueurs, preuves présentes dans le dossier, action permise)
sont vérifiées ensuite par notre code.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.actions.models import CatalogueActions
from app.catalogue.models import IncidentType

AUCUNE_ACTION = "aucune"


class DiagnosticLLM(BaseModel):
    """Diagnostic d'un incident, rédigé à partir des seules données fournies."""

    # Réponse du LLM = donnée non fiable : tout est revérifié par le code ensuite.
    model_config = ConfigDict(extra="forbid", title="diagnostic")

    cause_probable: str | None = Field(
        description="La cause la plus probable, en une phrase. null si les données manquent."
    )
    preuves: list[str] = Field(
        description="De 1 à 3 extraits recopiés mot pour mot du message ou des logs."
    )
    action_recommandee: str = Field(
        description="L'identifiant d'une action de la liste, ou 'aucune'."
    )
    justification_action: str | None = Field(
        description="Pourquoi cette action, en une phrase. null si l'action est 'aucune'."
    )
    action_hors_catalogue: str | None = Field(
        description="Une action utile absente de la liste, en une phrase. null sinon."
    )


def actions_permises(catalogue: CatalogueActions, type_incident: IncidentType) -> list[str]:
    """Les identifiants des actions du catalogue prévues pour ce type d'incident."""
    return [action.id for action in catalogue.actions if type_incident in action.incident_types]


def schema_pour(catalogue: CatalogueActions, type_incident: IncidentType) -> dict[str, Any]:
    """Le schéma JSON envoyé au LLM, avec la liste fermée des actions de ce type d'incident."""
    schema = DiagnosticLLM.model_json_schema()
    choix = [*actions_permises(catalogue, type_incident), AUCUNE_ACTION]
    schema["properties"]["action_recommandee"]["enum"] = choix
    return schema
