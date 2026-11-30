"""Fixtures partagées par les tests du catalogue d'actions."""

from typing import Any

import pytest


@pytest.fixture
def action_valide() -> dict[str, Any]:
    """Une action en lecture seule correcte. Un dictionnaire neuf à chaque test."""
    return {
        "id": "get_job_logs",
        "description": "Lire les logs d'un job de pipeline.",
        "effect": "read",
        "risk": "LOW",
        "incident_types": ["pipeline"],
    }


@pytest.fixture
def catalogue_actions_valide(action_valide: dict[str, Any]) -> dict[str, Any]:
    """Un catalogue de deux actions : une lecture et une modification."""
    relance = {
        "id": "retrigger_pipeline",
        "description": "Relancer un pipeline.",
        "effect": "write",
        "risk": "HIGH",
        "incident_types": ["pipeline"],
    }
    return {"version": 1, "actions": [action_valide, relance]}
