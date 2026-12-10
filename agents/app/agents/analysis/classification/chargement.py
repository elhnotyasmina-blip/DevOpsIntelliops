"""Chargement sûr du fichier des règles de classification."""

from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

import yaml

from ....actions.chargement import charger_actions
from ....actions.models import CatalogueActions
from ....catalogue.chargement import charger_catalogue
from ....catalogue.models import Catalogue
from .models import FichierClassification

FICHIER_PAR_DEFAUT = files("app.agents.analysis.classification") / "regles.yaml"


def verifier_actions(regles: FichierClassification, actions: CatalogueActions) -> None:
    """Refuse une règle qui propose une action absente du catalogue fermé."""
    inconnues = sorted(
        {
            regle.alors.action
            for regle in regles.regles
            if regle.alors.action is not None and actions.trouver(regle.alors.action) is None
        }
    )
    if inconnues:
        raise ValueError(f"action absente du catalogue : {', '.join(inconnues)}")


def verifier_composants(regles: FichierClassification, catalogue: Catalogue) -> None:
    """Refuse une règle qui vise un composant absent du catalogue (règle morte)."""
    connus = {composant.id for composant in catalogue.components}
    inconnus = sorted(
        {
            regle.si.component
            for regle in regles.regles
            if regle.si.component is not None and regle.si.component not in connus
        }
    )
    if inconnus:
        raise ValueError(f"composant absent du catalogue : {', '.join(inconnus)}")


def verifier_types(regles: FichierClassification, actions: CatalogueActions) -> None:
    """Refuse une règle dont l'action est interdite pour un des types d'incident qu'elle vise."""
    fautives = []
    for regle in regles.regles:
        if regle.alors.action is None or regle.si.incident_types is None:
            continue
        action = actions.trouver(regle.alors.action)
        if action is None:
            continue  # déjà refusée par verifier_actions
        for type_incident in regle.si.incident_types:
            if type_incident not in action.incident_types:
                fautives.append(regle.id)
                break
    if fautives:
        raise ValueError(f"action interdite pour le type d'incident : {', '.join(fautives)}")


def charger_classification(
    chemin: Path | None = None,
    actions: CatalogueActions | None = None,
    catalogue: Catalogue | None = None,
) -> FichierClassification:
    """Lit les règles (celles du projet par défaut), les valide, puis les compare
    au catalogue des actions et à celui des composants (ceux du projet par défaut)."""
    fichier: Path | Traversable = chemin if chemin is not None else FICHIER_PAR_DEFAUT
    donnees = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    regles = FichierClassification.model_validate(donnees)
    actions = actions if actions is not None else charger_actions()
    verifier_actions(regles, actions)
    verifier_types(regles, actions)
    verifier_composants(regles, catalogue if catalogue is not None else charger_catalogue())
    return regles
