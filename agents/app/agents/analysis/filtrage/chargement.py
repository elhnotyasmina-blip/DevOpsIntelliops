"""Chargement sûr du fichier des règles de filtrage."""

from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

import yaml

from ....catalogue.chargement import charger_catalogue
from ....catalogue.models import Catalogue
from .models import FichierRegles

FICHIER_PAR_DEFAUT = files("app.agents.analysis.filtrage") / "regles.yaml"


def verifier_composants(regles: FichierRegles, catalogue: Catalogue) -> None:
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


def charger_regles(
    chemin: Path | None = None, catalogue: Catalogue | None = None
) -> FichierRegles:
    """Lit le fichier des règles (celui du projet par défaut), le valide et le compare
    au catalogue (celui du projet par défaut)."""
    fichier: Path | Traversable = chemin if chemin is not None else FICHIER_PAR_DEFAUT
    donnees = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    regles = FichierRegles.model_validate(donnees)
    verifier_composants(regles, catalogue if catalogue is not None else charger_catalogue())
    return regles