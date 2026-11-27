"""Catalogue : structure d'un composant et du catalogue."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.catalogue.models import Catalogue, Component, IncidentType


def test_composant_valide_accepte(composant_valide: dict[str, Any]) -> None:
    composant = Component.model_validate(composant_valide)

    assert composant.incident_type is IncidentType.BACKEND
    assert composant.depends_on == ("postgres",)


def test_listes_vides_par_defaut(composant_valide: dict[str, Any]) -> None:
    del composant_valide["depends_on"]
    del composant_valide["aliases"]

    composant = Component.model_validate(composant_valide)

    assert composant.depends_on == ()
    assert composant.aliases == ()


@pytest.mark.parametrize("identifiant", ["", "Backend", "back end", "-backend", "a" * 101])
def test_id_invalide_refuse(composant_valide: dict[str, Any], identifiant: str) -> None:
    composant_valide["id"] = identifiant

    with pytest.raises(ValidationError):
        Component.model_validate(composant_valide)


def test_type_incident_hors_liste_refuse(composant_valide: dict[str, Any]) -> None:
    composant_valide["incident_type"] = "database"

    with pytest.raises(ValidationError):
        Component.model_validate(composant_valide)


def test_cle_mal_ecrite_refusee(composant_valide: dict[str, Any]) -> None:
    composant_valide["depend_on"] = composant_valide.pop("depends_on")

    with pytest.raises(ValidationError):
        Component.model_validate(composant_valide)


def test_composant_immuable(composant_valide: dict[str, Any]) -> None:
    composant = Component.model_validate(composant_valide)

    with pytest.raises(ValidationError):
        composant.critical = False  # type: ignore[misc]


def test_catalogue_valide_accepte(composant_valide: dict[str, Any]) -> None:
    composant_valide["depends_on"] = []

    catalogue = Catalogue.model_validate({"version": 1, "components": [composant_valide]})

    assert len(catalogue.components) == 1


def test_catalogue_vide_refuse() -> None:
    with pytest.raises(ValidationError):
        Catalogue.model_validate({"version": 1, "components": []})


def test_version_inconnue_refusee(composant_valide: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Catalogue.model_validate({"version": 2, "components": [composant_valide]})