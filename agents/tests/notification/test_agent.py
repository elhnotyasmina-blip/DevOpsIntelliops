"""Tests de réception du contrat officiel de l'Agent 2."""
import json
from typing import Any
from uuid import uuid4

import pytest

from app.agents.notification.agent import recevoir_analyse
from app.contracts.analyse import Analyse
from app.contracts.schemas import DOSSIER_EXEMPLES
from app.contracts.validation import AnalyseInvalide


def charger_exemple(nom: str) -> dict[str, Any]:
    donnees: dict[str, Any] = json.loads(
        (DOSSIER_EXEMPLES / nom).read_text(encoding="utf-8")
    )
    return donnees


@pytest.fixture
def donnees_analyse() -> dict[str, Any]:
    return charger_exemple("analyse.v1.preliminary.json")


@pytest.mark.parametrize(
    "nom",
    [
        "analyse.v1.preliminary.json",
        "analyse.v2.complete.json",
        "analyse.v2.degraded.json",
    ],
)
def test_accepter_analyse_officielle(nom: str) -> None:
    donnees = charger_exemple(nom)

    resultat = recevoir_analyse(donnees)

    assert isinstance(resultat, Analyse)
    assert str(resultat.incident_id) == donnees["incident_id"]
    assert resultat.version == donnees["version"]
    assert resultat.trace_id == donnees["trace_id"]
    assert resultat.summary == donnees["summary"]


@pytest.mark.parametrize(
    "champ",
    ["incident_id", "version", "criticality", "summary"],
)
def test_refuser_champ_manquant(
    donnees_analyse: dict[str, Any],
    champ: str,
) -> None:
    del donnees_analyse[champ]

    with pytest.raises(AnalyseInvalide):
        recevoir_analyse(donnees_analyse)


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [
        ("version", 0),
        ("criticality", "INVALID"),
        ("schema_version", "9.0"),
        ("incident_id", "invalid-uuid"),
    ],
)
def test_refuser_valeur_invalide(
    donnees_analyse: dict[str, Any],
    champ: str,
    valeur: Any,
) -> None:
    donnees_analyse[champ] = valeur

    with pytest.raises(AnalyseInvalide):
        recevoir_analyse(donnees_analyse)


def test_refuser_champ_inconnu(
    donnees_analyse: dict[str, Any],
) -> None:
    donnees_analyse["unexpected_field"] = True

    with pytest.raises(AnalyseInvalide):
        recevoir_analyse(donnees_analyse)



def test_erreur_sans_divulgation_de_secret(
    donnees_analyse: dict[str, Any],
) -> None:
    secret = f"SECRET_TEST_{uuid4().hex}"
    donnees_analyse["criticality"] = secret

    with pytest.raises(AnalyseInvalide) as erreur:
        recevoir_analyse(donnees_analyse)

    assert secret not in str(erreur.value)
    assert secret not in str(erreur.value.erreurs)



def test_preserver_approbation_action_sensible() -> None:
    donnees = charger_exemple("analyse.v2.complete.json")

    resultat = recevoir_analyse(donnees)

    assert resultat.recommended_action is not None
    assert resultat.recommended_action.requires_approval is True
    assert resultat.human_review_required is False


def test_preserver_revue_humaine_analyse_degradee() -> None:
    donnees = charger_exemple("analyse.v2.degraded.json")

    resultat = recevoir_analyse(donnees)

    assert resultat.human_review_required is True
    assert resultat.recommended_action is not None
    assert resultat.recommended_action.requires_approval is False


def test_refuser_action_risquee_sans_approbation() -> None:
    donnees = charger_exemple("analyse.v2.complete.json")
    donnees["recommended_action"]["requires_approval"] = False

    with pytest.raises(AnalyseInvalide):
        recevoir_analyse(donnees)
