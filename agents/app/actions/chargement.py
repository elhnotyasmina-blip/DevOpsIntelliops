"""Chargement sûr du catalogue d'actions."""

from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

import yaml

from .models import CatalogueActions

FICHIER_PAR_DEFAUT = files("app.actions") / "actions.yaml"


def charger_actions(chemin: Path | None = None) -> CatalogueActions:
    """Lit le catalogue d'actions YAML (celui du projet par défaut) et le valide."""
    fichier: Path | Traversable = chemin if chemin is not None else FICHIER_PAR_DEFAUT
    donnees = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    return CatalogueActions.model_validate(donnees)
