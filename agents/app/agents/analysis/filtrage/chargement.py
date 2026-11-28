"""Chargement sûr du fichier des règles de filtrage."""

from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

import yaml

from .models import FichierRegles

FICHIER_PAR_DEFAUT = files("app.agents.analysis.filtrage") / "regles.yaml"


def charger_regles(chemin: Path | None = None) -> FichierRegles:
    """Lit le fichier des règles (celui du projet par défaut) et le valide."""
    fichier: Path | Traversable = chemin if chemin is not None else FICHIER_PAR_DEFAUT
    donnees = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    return FichierRegles.model_validate(donnees)