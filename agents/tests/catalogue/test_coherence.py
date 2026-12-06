"""Catalogue : règles de cohérence entre composants."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.catalogue.models import Catalogue, Component


def test_catalogue_coherent_accepte(catalogue_valide: dict[str, Any]) -> None:
    catalogue = Catalogue.model_validate(catalogue_valide)

    assert [composant.id for composant in catalogue.components] == ["backend", "postgres"]


def test_id_en_double_refuse(catalogue_valide: dict[str, Any]) -> None:
    catalogue_valide["components"][1]["id"] = "backend"

    with pytest.raises(ValidationError, match="id en double"):
        Catalogue.model_validate(catalogue_valide)


def test_dependance_inconnue_refusee(catalogue_valide: dict[str, Any]) -> None:
    catalogue_valide["components"][0]["depends_on"] = ["postgre"]

    with pytest.raises(ValidationError, match="composants inconnus"):
        Catalogue.model_validate(catalogue_valide)


def test_dependance_vers_soi_meme_refusee(catalogue_valide: dict[str, Any]) -> None:
    catalogue_valide["components"][0]["depends_on"] = ["backend"]

    with pytest.raises(ValidationError, match="dépend de lui-même"):
        Catalogue.model_validate(catalogue_valide)


def test_alias_en_double_refuse(catalogue_valide: dict[str, Any]) -> None:
    catalogue_valide["components"][1]["aliases"] = ["api"]

    with pytest.raises(ValidationError, match="alias en double"):
        Catalogue.model_validate(catalogue_valide)


def test_alias_identique_a_un_id_refuse(catalogue_valide: dict[str, Any]) -> None:
    catalogue_valide["components"][1]["aliases"] = ["backend"]

    with pytest.raises(ValidationError, match="alias identique à un id"):
        Catalogue.model_validate(catalogue_valide)


@pytest.mark.parametrize("type_incident", ["PIPELINE", "VULNERABILITY"])
def test_type_evenementiel_refuse_pour_un_composant(
    composant_valide: dict[str, Any], type_incident: str
) -> None:
    composant_valide["incident_type"] = type_incident

    with pytest.raises(ValidationError, match="pipeline ni vulnerability"):
        Component.model_validate(composant_valide)

