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