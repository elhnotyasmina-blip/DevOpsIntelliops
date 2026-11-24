"""Contrat Event : règles de validation des valeurs (rapport, L(1) p.50)."""

from datetime import timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from app.contracts.event import Event

CHAMPS_DATE = ["timestamp", "collected_at"]


@pytest.mark.parametrize("champ", CHAMPS_DATE)
def test_date_sans_fuseau_refusee(donnees_valides: dict[str, Any], champ: str) -> None:
    donnees_valides[champ] = "2026-11-20T10:15:00"

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


@pytest.mark.parametrize("champ", CHAMPS_DATE)
def test_date_avec_decalage_convertie_en_utc(donnees_valides: dict[str, Any], champ: str) -> None:
    donnees_valides[champ] = "2026-11-20T12:15:00+02:00"

    evenement = Event.model_validate(donnees_valides)
    date = getattr(evenement, champ)

    assert date.utcoffset() == timedelta(0)
    assert date.hour == 10
    assert date.minute == 15


@pytest.mark.parametrize(
    "origin_id",
    [
        "",
        "   ",
        "gitlab:pipeline: 48213",
        "gitlab:pipeline:48213\n",
        "a" * 257,
    ],
)
def test_origin_id_invalide_refuse(donnees_valides: dict[str, Any], origin_id: str) -> None:
    donnees_valides["origin_id"] = origin_id

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


def test_origin_id_de_256_caracteres_accepte(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["origin_id"] = "a" * 256

    evenement = Event.model_validate(donnees_valides)

    assert len(evenement.origin_id) == 256