"""Catalogue d'actions : liste fermée, chargée de façon sûre."""

from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from app.actions.chargement import charger_actions
from app.actions.models import CatalogueActions, Effect


def test_catalogue_du_projet_couvre_les_scenarios() -> None:
    ids = {action.id for action in charger_actions().actions}

    assert {"get_job_logs", "retrigger_pipeline", "get_image_info", "redeploy_image"} <= ids


def test_seules_les_modifications_exigent_une_approbation() -> None:
    for action in charger_actions().actions:
        assert action.requires_approval is (action.effect is Effect.WRITE)


def test_trouver_une_action(catalogue_actions_valide: dict[str, Any]) -> None:
    catalogue = CatalogueActions.model_validate(catalogue_actions_valide)

    trouvee = catalogue.trouver("retrigger_pipeline")

    assert trouvee is not None
    assert trouvee.requires_approval is True
    assert catalogue.trouver("rm -rf /") is None


@pytest.mark.parametrize(
    ("changements", "message"),
    [
        ({"effect": "READ", "risk": "HIGH"}, "lecture seule est de risque LOW"),
        ({"effect": "WRITE", "risk": "LOW"}, "modification est au moins de risque MEDIUM"),
        ({"command": "kubectl rollout restart"}, "Extra inputs are not permitted"),
        ({"incident_types": []}, "at least 1 item"),
        ({"id": "Get-Job-Logs"}, "String should match pattern"),
    ],
)
def test_action_incorrecte_refusee(
    catalogue_actions_valide: dict[str, Any], changements: dict[str, Any], message: str
) -> None:
    catalogue_actions_valide["actions"][0].update(changements)

    with pytest.raises(ValidationError, match=message):
        CatalogueActions.model_validate(catalogue_actions_valide)


def test_id_en_double_refuse(catalogue_actions_valide: dict[str, Any]) -> None:
    catalogue_actions_valide["actions"][1]["id"] = "get_job_logs"

    with pytest.raises(ValidationError, match="id en double : get_job_logs"):
        CatalogueActions.model_validate(catalogue_actions_valide)


def test_yaml_ne_peut_pas_executer_de_code(tmp_path: Path) -> None:
    fichier = tmp_path / "actions.yaml"
    fichier.write_text("version: !!python/object/apply:os.system ['echo pirate']", encoding="utf-8")

    with pytest.raises(yaml.YAMLError):
        charger_actions(fichier)
