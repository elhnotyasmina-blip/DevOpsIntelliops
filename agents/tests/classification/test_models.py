"""Tests des modèles des règles de classification."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.agents.analysis.classification.models import FichierClassification, RegleClassification


def test_regle_valide_acceptee(regle_valide: dict[str, Any]) -> None:
    regle = RegleClassification.model_validate(regle_valide)
    assert regle.si.message_contient == "too many clients already"
    assert regle.alors.action == "get_container_logs"
    assert regle.alors.confiance == 0.9


def test_regle_sans_action_acceptee(regle_valide: dict[str, Any]) -> None:
    """Une règle peut reconnaître une cause sans proposer d'action."""
    del regle_valide["alors"]["action"]
    del regle_valide["alors"]["justification"]
    assert RegleClassification.model_validate(regle_valide).alors.action is None


@pytest.mark.parametrize("identifiant", ["C-1", "c-001", "F-001", "C-0001", ""])
def test_id_mal_forme_refuse(regle_valide: dict[str, Any], identifiant: str) -> None:
    regle_valide["id"] = identifiant
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


@pytest.mark.parametrize("confiance", [-0.1, 1.1])
def test_confiance_hors_de_0_a_1_refusee(regle_valide: dict[str, Any], confiance: float) -> None:
    regle_valide["alors"]["confiance"] = confiance
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


@pytest.mark.parametrize("champ", ["cause", "confiance"])
def test_diagnostic_incomplet_refuse(regle_valide: dict[str, Any], champ: str) -> None:
    del regle_valide["alors"][champ]
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


@pytest.mark.parametrize("cause", ["", "   "])
def test_cause_vide_refusee(regle_valide: dict[str, Any], cause: str) -> None:
    regle_valide["alors"]["cause"] = cause
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


def test_source_obligatoire(regle_valide: dict[str, Any]) -> None:
    """Sans source, la cause n'est pas défendable."""
    del regle_valide["source"]
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


@pytest.mark.parametrize("action", ["Get-Logs", "rm -rf /", "get logs"])
def test_action_mal_formee_refusee(regle_valide: dict[str, Any], action: str) -> None:
    regle_valide["alors"]["action"] = action
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


def test_regle_sans_condition_refusee(regle_valide: dict[str, Any]) -> None:
    """Conditions reprises du filtrage : une règle sans condition correspondrait à tout."""
    regle_valide["si"] = {}
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


def test_champ_inconnu_refuse(regle_valide: dict[str, Any]) -> None:
    regle_valide["alors"]["criticite"] = "HIGH"
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


def test_ids_en_double_refuses(regle_valide: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="C-001"):
        FichierClassification.model_validate(
            {"version": 1, "revision": 1, "regles": [regle_valide, regle_valide]}
        )


def test_fichier_valide(regle_valide: dict[str, Any]) -> None:
    fichier = FichierClassification.model_validate(
        {"version": 1, "revision": 1, "regles": [regle_valide]}
    )
    assert [r.id for r in fichier.regles] == ["C-001"]


def test_action_sans_types_refusee(regle_valide: dict[str, Any]) -> None:
    """Sans incident_types, on ne pourrait pas vérifier que l'action est permise."""
    del regle_valide["si"]["incident_types"]
    with pytest.raises(ValidationError, match="incident_types"):
        RegleClassification.model_validate(regle_valide)


def test_sans_action_types_facultatifs(regle_valide: dict[str, Any]) -> None:
    """Sans action, la règle ne propose rien de risqué : incident_types peut manquer."""
    del regle_valide["si"]["incident_types"]
    del regle_valide["alors"]["action"]
    del regle_valide["alors"]["justification"]
    assert RegleClassification.model_validate(regle_valide).si.incident_types is None


@pytest.mark.parametrize("types", [[], ["INCONNU"]])
def test_types_vides_ou_inconnus_refuses(regle_valide: dict[str, Any], types: list[str]) -> None:
    regle_valide["si"]["incident_types"] = types
    with pytest.raises(ValidationError):
        RegleClassification.model_validate(regle_valide)


def test_action_sans_justification_refusee(regle_valide: dict[str, Any]) -> None:
    """Une action proposée doit dire pourquoi elle aide."""
    del regle_valide["alors"]["justification"]
    with pytest.raises(ValidationError, match="action et justification vont ensemble"):
        RegleClassification.model_validate(regle_valide)


def test_justification_sans_action_refusee(regle_valide: dict[str, Any]) -> None:
    del regle_valide["alors"]["action"]
    with pytest.raises(ValidationError, match="action et justification vont ensemble"):
        RegleClassification.model_validate(regle_valide)


def test_revision_obligatoire(regle_valide: dict[str, Any]) -> None:
    """Sans révision, config_version ne dirait pas quel contenu a produit l'analyse."""
    with pytest.raises(ValidationError):
        FichierClassification.model_validate({"version": 1, "regles": [regle_valide]})
