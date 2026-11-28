"""Catalogue : chargement sûr du fichier YAML."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.catalogue.chargement import charger_catalogue

YAML_VALIDE = """
version: 1
components:
  - id: backend
    name: API
    critical: true
    incident_type: backend
"""


def test_catalogue_du_projet_se_charge() -> None:
    catalogue = charger_catalogue()

    assert len(catalogue.components) >= 1


def test_fichier_valide_charge(tmp_path: Path) -> None:
    fichier = tmp_path / "components.yaml"
    fichier.write_text(YAML_VALIDE, encoding="utf-8")

    catalogue = charger_catalogue(fichier)

    assert catalogue.components[0].id == "backend"


def test_yaml_mal_forme_refuse(tmp_path: Path) -> None:
    fichier = tmp_path / "components.yaml"
    fichier.write_text("components: [backend", encoding="utf-8")

    with pytest.raises(yaml.YAMLError):
        charger_catalogue(fichier)


def test_balise_python_refusee(tmp_path: Path) -> None:
    fichier = tmp_path / "components.yaml"
    fichier.write_text("!!python/object/apply:os.system ['echo PIRATE']", encoding="utf-8")

    with pytest.raises(yaml.YAMLError):
        charger_catalogue(fichier)


def test_contenu_invalide_refuse(tmp_path: Path) -> None:
    fichier = tmp_path / "components.yaml"
    contenu = YAML_VALIDE.replace("critical: true", "critical: peut-etre")
    fichier.write_text(contenu, encoding="utf-8")

    with pytest.raises(ValidationError):
        charger_catalogue(fichier)