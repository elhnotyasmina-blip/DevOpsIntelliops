"""Chargement sûr du catalogue des composants."""

from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

import yaml

from .models import Catalogue

FICHIER_PAR_DEFAUT = files("app.catalogue") / "components.yaml"


def charger_catalogue(chemin: Path | None = None) -> Catalogue:
    """Lit le catalogue YAML (celui du projet par défaut) et le valide."""
    fichier: Path | Traversable = chemin if chemin is not None else FICHIER_PAR_DEFAUT
    donnees = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    return Catalogue.model_validate(donnees)