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


@pytest.mark.parametrize("message", ["", "   ", "\n\t", "a" * 4001])
def test_message_invalide_refuse(donnees_valides: dict[str, Any], message: str) -> None:
    donnees_valides["message"] = message

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


@pytest.mark.parametrize(
    "message",
    [
        "a" * 4000,
        "Job unit-tests failed\nexit code 1",
        " Job failed ",
    ],
)
def test_message_valide_conserve_tel_quel(donnees_valides: dict[str, Any], message: str) -> None:
    donnees_valides["message"] = message

    evenement = Event.model_validate(donnees_valides)

    assert evenement.message == message


def test_severity_hors_liste_refusee(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["severity"] = "URGENT"

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


def test_flag_inconnu_refuse(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["flags"] = ["FOO"]

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


@pytest.mark.parametrize("component", ["", "   ", "a" * 101])
def test_component_invalide_refuse(donnees_valides: dict[str, Any], component: str) -> None:
    donnees_valides["component"] = component

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)

LONGUEURS_MAX = [("raw_ref", 255), ("trace_id", 100), ("log_level", 20)]


@pytest.mark.parametrize(("champ", "limite"), LONGUEURS_MAX)
def test_texte_trop_long_refuse(
    donnees_valides: dict[str, Any], champ: str, limite: int
) -> None:
    donnees_valides[champ] = "a" * (limite + 1)

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


@pytest.mark.parametrize(("champ", "limite"), LONGUEURS_MAX)
def test_texte_a_la_limite_garde(
    donnees_valides: dict[str, Any], champ: str, limite: int
) -> None:
    donnees_valides[champ] = "a" * limite

    evenement = Event.model_validate(donnees_valides)

    assert len(getattr(evenement, champ)) == limite
