"""Filtrage : chargement sûr du fichier des règles."""

from datetime import date
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.agents.analysis.filtrage.chargement import charger_regles
from app.catalogue.models import Catalogue

YAML_VALIDE = """
version: 1
regles:
  - id: F-020
    version: 1
    si:
      environment: TEST
      event_type: SERVICE_DOWN
    alors: ECARTER
    motif: Maintenance prévue de l'environnement de test
    expire_le: 2026-12-31
"""


def test_regles_du_projet_se_chargent() -> None:
    regles = charger_regles().regles

    assert len(regles) >= 1


def test_fichier_valide_charge(tmp_path: Path) -> None:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text(YAML_VALIDE, encoding="utf-8")

    regle = charger_regles(fichier).regles[0]

    assert regle.id == "F-020"
    assert regle.expire_le == date(2026, 12, 31)


def test_yaml_mal_forme_refuse(tmp_path: Path) -> None:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text("regles: [F-001", encoding="utf-8")

    with pytest.raises(yaml.YAMLError):
        charger_regles(fichier)


def test_balise_python_refusee(tmp_path: Path) -> None:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text("!!python/object/apply:os.system ['echo PIRATE']", encoding="utf-8")

    with pytest.raises(yaml.YAMLError):
        charger_regles(fichier)


def test_fichier_vide_refuse(tmp_path: Path) -> None:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text("", encoding="utf-8")

    with pytest.raises(ValidationError):
        charger_regles(fichier)


def avec_composant(composant: str) -> str:
    """YAML_VALIDE avec une condition component en plus."""
    condition = "      event_type: SERVICE_DOWN\n"
    return YAML_VALIDE.replace(condition, f"{condition}      component: {composant}\n")


@pytest.fixture
def petit_catalogue() -> Catalogue:
    """Un catalogue d'un seul composant, indépendant de components.yaml."""
    return Catalogue.model_validate(
        {
            "version": 1,
            "components": [
                {
                    "id": "backend",
                    "name": "API de l'application",
                    "critical": True,
                    "incident_type": "BACKEND",
                }
            ],
        }
    )


def test_composant_du_catalogue_accepte(tmp_path: Path, petit_catalogue: Catalogue) -> None:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text(avec_composant("backend"), encoding="utf-8")

    regle = charger_regles(fichier, petit_catalogue).regles[0]

    assert regle.si.component == "backend"


def test_composant_hors_catalogue_refuse(tmp_path: Path, petit_catalogue: Catalogue) -> None:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text(avec_composant("backend-apii"), encoding="utf-8")

    with pytest.raises(ValueError, match="absent du catalogue : backend-apii"):
        charger_regles(fichier, petit_catalogue)
        

def test_contenu_invalide_refuse(tmp_path: Path) -> None:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text(YAML_VALIDE.replace("alors: ECARTER", "alors: supprimer"), encoding="utf-8")

    with pytest.raises(ValidationError):
        charger_regles(fichier)