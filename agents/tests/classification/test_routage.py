"""Tests du routage : règle seule ou RAG + LLM."""

import pytest

from app.agents.analysis.classification.models import Diagnostic
from app.agents.analysis.classification.moteur import ResultatClassification
from app.agents.analysis.classification.routage import SEUIL_REGLE, Route, choisir_route


def resultat(confiance: float) -> ResultatClassification:
    """Le résultat d'une règle qui a correspondu, avec la confiance voulue."""
    return ResultatClassification(
        diagnostic=Diagnostic(cause="Cause connue.", action=None, confiance=confiance),
        source="Documentation",
        regle_id="C-001",
        regle_version=1,
        revision_fichier=1,
    )


def test_seuil_de_depart() -> None:
    assert SEUIL_REGLE == 0.8


def test_cas_inconnu_va_au_llm() -> None:
    assert choisir_route(None) is Route.LLM


@pytest.mark.parametrize(
    ("confiance", "route"),
    [
        (0.9, Route.REGLE),
        (0.8, Route.REGLE),  # le seuil lui-même suffit (>=)
        (0.79, Route.LLM),
        (0.6, Route.LLM),  # C-003 : la règle reconnaît la faille, le LLM cherche le correctif
    ],
)
def test_confiance_comparee_au_seuil(confiance: float, route: Route) -> None:
    assert choisir_route(resultat(confiance)) is route


def test_seuil_modifiable() -> None:
    """Le seuil est un paramètre : on pourra le calibrer sans changer le code."""
    assert choisir_route(resultat(0.9), seuil=0.95) is Route.LLM
