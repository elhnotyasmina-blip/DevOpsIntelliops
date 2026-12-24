"""Fixtures partagées par les tests de la classification."""

from typing import Any

import pytest


@pytest.fixture
def regle_valide() -> dict[str, Any]:
    """Une règle correcte : base de données saturée."""
    return {
        "id": "C-001",
        "version": 1,
        "si": {
            "incident_types": ["INFRASTRUCTURE"],
            "message_contient": "too many clients already",
        },
        "alors": {
            "cause": "Connexions à la base saturées (limite max_connections atteinte).",
            "action": "get_container_logs",
            "justification": "Les logs du conteneur montrent quels clients se connectent.",
            "confiance": 0.9,
        },
        "source": "Documentation PostgreSQL : message « too many clients already »",
    }
