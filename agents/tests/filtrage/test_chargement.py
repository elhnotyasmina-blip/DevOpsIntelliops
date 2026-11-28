"""Filtrage : chargement sûr du fichier des règles."""

from datetime import date
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.agents.analysis.filtrage.chargement import charger_regles

YAML_VALIDE = """
version: 1
regles:
  - id: F-020
    version: 1
    si:
      environment: TEST
      event_type: SERVICE_DOWN
    alors: ecarter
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


def test_contenu_invalide_refuse(tmp_path: Path) -> None:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text(YAML_VALIDE.replace("alors: ecarter", "alors: supprimer"), encoding="utf-8")

    with pytest.raises(ValidationError):
        charger_regles(fichier)