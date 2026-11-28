"""Contrat Event : une erreur de validation ne fait jamais fuiter la valeur reçue."""

from typing import Any

import pytest

from app.contracts.event import Event
from app.contracts.validation import EvenementInvalide, valider_evenement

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

    assert erreur.value.erreurs[0]["champ"] == "message"   # .message
    