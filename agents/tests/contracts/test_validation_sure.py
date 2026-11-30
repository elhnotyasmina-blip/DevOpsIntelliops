"""Contrat Event : une erreur de validation ne fait jamais fuiter la valeur reçue."""

from typing import Any

import pytest

from app.contracts.analyse import Analyse
from app.contracts.event import Event
from app.contracts.validation import (
    AnalyseInvalide,
    EvenementInvalide,
    valider_analyse,
    valider_evenement,
)

VALEUR_SENSIBLE = "jeton=XYZ-NE-DOIT-PAS-FUITER"


def test_evenement_valide_retourne_un_event(donnees_valides: dict[str, Any]) -> None:
    evenement = valider_evenement(donnees_valides)

    assert isinstance(evenement, Event)


def test_erreur_ne_contient_pas_la_valeur_fautive(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["message"] = VALEUR_SENSIBLE * 200

    with pytest.raises(EvenementInvalide) as erreur:
        valider_evenement(donnees_valides)

    assert VALEUR_SENSIBLE not in str(erreur.value)
    assert VALEUR_SENSIBLE not in repr(erreur.value.erreurs)


def test_erreur_ne_garde_pas_l_erreur_pydantic_d_origine(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["message"] = VALEUR_SENSIBLE * 200

    with pytest.raises(EvenementInvalide) as erreur:
        valider_evenement(donnees_valides)

    assert erreur.value.__cause__ is None
    assert erreur.value.__suppress_context__


def test_erreur_indique_le_champ_fautif(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["message"] = VALEUR_SENSIBLE * 200

    with pytest.raises(EvenementInvalide) as erreur:
        valider_evenement(donnees_valides)

    assert erreur.value.erreurs[0]["champ"] == "message"  # .message


def test_analyse_valide_retourne_une_analyse(analyse_valide: dict[str, Any]) -> None:
    assert isinstance(valider_analyse(analyse_valide), Analyse)


def test_erreur_analyse_ne_contient_pas_le_texte_recu(analyse_valide: dict[str, Any]) -> None:
    analyse_valide["summary"] = VALEUR_SENSIBLE * 200  # texte du LLM, trop long

    with pytest.raises(AnalyseInvalide) as erreur:
        valider_analyse(analyse_valide)

    assert VALEUR_SENSIBLE not in str(erreur.value)
    assert VALEUR_SENSIBLE not in repr(erreur.value.erreurs)
    assert erreur.value.__cause__ is None
    assert erreur.value.erreurs[0]["champ"] == "summary"


def test_erreur_de_coherence_nomme_la_regle(analyse_valide: dict[str, Any]) -> None:
    analyse_valide["analysis_status"] = "incomplete"  # incomplete + action

    with pytest.raises(AnalyseInvalide) as erreur:
        valider_analyse(analyse_valide)

    assert erreur.value.erreurs[0]["champ"] == "(coherence)"
    assert "ne propose aucune action" in erreur.value.erreurs[0]["message"]
