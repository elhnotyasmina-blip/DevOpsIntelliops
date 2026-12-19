"""Fixtures partagées par les tests du filtrage."""

from typing import Any

import pytest


@pytest.fixture
def regle_valide() -> dict[str, Any]:
    """Une règle correcte : écarter les événements INFO."""
    return{
        "id": "F-001",
        "version": 1,
        "si": {"severity": "INFO"},
        "alors": "ECARTER",
        "motif": "Événement informatif, sans action attendue",
    }