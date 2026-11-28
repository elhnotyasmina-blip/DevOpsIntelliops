"""Fixtures partagées par les tests du catalogue."""

from typing import Any

import pytest


@pytest.fixture
def composant_valide() -> dict[str, Any]:
    """Un composant correct. Un dictionnaire neuf à chaque test."""
    return {
        "id": "backend",
        "name": "API de l'application",
        "critical": True,
        "incident_type": "backend",
        "depends_on": ["postgres"],
        "aliases": ["api"],
    }

@pytest.fixture
def catalogue_valide(composant_valide: dict[str, Any]) -> dict[str, Any]:
    """Un catalogue correct de deux composants : backend dépend de postgres."""
    postgres = {
        "id": "postgres",
        "name": "Base de données",
        "critical": True,
        "incident_type": "infrastructure",
        "aliases": ["db"],
    }
    return {"version": 1, "components": [composant_valide, postgres]}