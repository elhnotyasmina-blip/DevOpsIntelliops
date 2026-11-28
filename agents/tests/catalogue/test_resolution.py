"""Tests de la résolution d'un nom reçu d'une source vers un id du catalogue."""

from typing import Any

import pytest

from app.catalogue.models import Catalogue
from app.catalogue.resolution import COMPOSANT_INCONNU, construire_index, resoudre


@pytest.fixture
def index( catalogue_valide: dict[str, Any]) -> dict[str, str]:
    """Index du catalogue de test : backend (alias api) et postgres (alias db)."""
    return construire_index(Catalogue.model_validate(catalogue_valide))


@pytest.mark.parametrize(
    ("nom", "attendu"),
    [
        ("backend", "backend"),
        ("api", "backend"),
        ("db", "postgres"),
        ("API", "backend"),
        ("  Postgres  ", "postgres"),
    ],
)
def test_nom_resolu(index: dict[str, str], nom: str, attendu: str) -> None:
    assert resoudre(index, nom) == attendu


@pytest.mark.parametrize("nom", ["mailer", "", "   ", "back end"])
def test_nom_inconnu(index: dict[str, str], nom: str) -> None:
    assert resoudre(index, nom) == COMPOSANT_INCONNU


def test_inconnu_ne_peut_pas_etre_un_id() -> None:
    assert COMPOSANT_INCONNU != COMPOSANT_INCONNU.lower()