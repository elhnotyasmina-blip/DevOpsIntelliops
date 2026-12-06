"""Tests des modèles des règles de filtrage."""

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from app.agents.analysis.filtrage.models import Decision, FichierRegles, Regle
from app.contracts.event import Severity


def test_regle_valide_acceptee(regle_valide: dict[str, Any]) -> None:
    regle = Regle.model_validate(regle_valide)
    assert regle.si.severity == Severity.INFO
    assert regle.alors == Decision.ECARTER
    assert regle.expire_le is None


def test_decisions_en_majuscules() -> None:
    assert {d.value for d in Decision} == {"ECARTER", "RETENIR"}


def test_decision_en_minuscules_refusee(regle_valide: dict[str, Any]) -> None:
    regle_valide["alors"] = "ecarter"
    with pytest.raises(ValidationError):
        Regle.model_validate(regle_valide)


def test_expire_le_comme_date(regle_valide: dict[str, Any]) -> None:
    regle_valide["expire_le"] = "2026-12-30"
    assert Regle.model_validate(regle_valide).expire_le == date(2026, 12, 30)


@pytest.mark.parametrize("identifiant", ["F-1", "f-001", "X-001", "F-0001", ""])
def test_id_mal_forme_refuse(regle_valide: dict[str, Any], identifiant: str) -> None:
    regle_valide["id"] = identifiant
    with pytest.raises(ValidationError):
        Regle.model_validate(regle_valide)      # return object (regle) or error


@pytest.mark.parametrize("condition", [{}, {"severity": None}])
def test_regle_sans_condition_refusee(regle_valide: dict[str, Any], condition: Any) -> None:
    regle_valide["si"] = condition
    with pytest.raises(ValidationError, match="au moins une condition"):
        Regle.model_validate(regle_valide)


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [
        ("alors", "supprimer"),
        ("motif", " "),
        ("version", 0),
        ("expire_le", "bientôt"),
    ]
)
def test_valeur_invalide_refusee(regle_valide: dict[str, Any], champ: str, valeur: Any) -> None:
    regle_valide[champ] = valeur

    with pytest.raises(ValidationError):
        Regle.model_validate(regle_valide)


def test_severite_hors_liste_refusee(regle_valide: dict[str, Any]) -> None:
    regle_valide["si"] = {"severity": "URGENT"}
    with pytest.raises(ValidationError):
        Regle.model_validate(regle_valide)


def test_fichier_sans_regle_accepte() -> None:
    assert FichierRegles.model_validate({"version": 1, "regles": []}).regles == ()


def test_ids_en_double_refuses(regle_valide: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="en double : F-001"):
        FichierRegles.model_validate({"version": 1, "regles": [regle_valide, regle_valide]})