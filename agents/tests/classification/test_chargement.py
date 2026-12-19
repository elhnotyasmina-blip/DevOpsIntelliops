"""Classification : chargement sûr du fichier des règles."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.agents.analysis.classification.chargement import charger_classification

YAML_VALIDE = """
version: 1
regles:
  - id: C-010
    version: 1
    si:
      event_type: SERVICE_DOWN
      component: backend
    alors:
      cause: Le service ne répond plus.
      action: restart_service
      confiance: 0.7
    source: Runbook de l'équipe
"""


def ecrire(tmp_path: Path, contenu: str) -> Path:
    fichier = tmp_path / "regles.yaml"
    fichier.write_text(contenu, encoding="utf-8")
    return fichier


def test_regles_du_projet_se_chargent() -> None:
    """Le vrai fichier est valide, ses actions et ses composants existent."""
    assert len(charger_classification().regles) >= 1


def test_fichier_valide_charge(tmp_path: Path) -> None:
    regle = charger_classification(ecrire(tmp_path, YAML_VALIDE)).regles[0]

    assert regle.id == "C-010"
    assert regle.alors.action == "restart_service"


def test_action_hors_catalogue_refusee(tmp_path: Path) -> None:
    contenu = YAML_VALIDE.replace("restart_service", "delete_database")

    with pytest.raises(ValueError, match="action absente du catalogue : delete_database"):
        charger_classification(ecrire(tmp_path, contenu))


def test_composant_hors_catalogue_refuse(tmp_path: Path) -> None:
    contenu = YAML_VALIDE.replace("component: backend", "component: inconnu")

    with pytest.raises(ValueError, match="composant absent du catalogue : inconnu"):
        charger_classification(ecrire(tmp_path, contenu))


def test_yaml_mal_forme_refuse(tmp_path: Path) -> None:
    with pytest.raises(yaml.YAMLError):
        charger_classification(ecrire(tmp_path, "regles: [C-001"))


def test_balise_python_refusee(tmp_path: Path) -> None:
    """safe_load : une balise Python n'est jamais exécutée."""
    with pytest.raises(yaml.YAMLError):
        charger_classification(ecrire(tmp_path, "!!python/object/apply:os.system ['echo PIRATE']"))


def test_fichier_vide_refuse(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        charger_classification(ecrire(tmp_path, ""))
