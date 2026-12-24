"""Fixtures partagées par les tests du LLM de l'Agent 2."""

import pytest

from app.actions.models import CatalogueActions


@pytest.fixture
def catalogue_actions() -> CatalogueActions:
    """Deux actions pour les pipelines, une pour les vulnérabilités."""
    return CatalogueActions.model_validate(
        {
            "version": 1,
            "actions": [
                {
                    "id": "get_job_logs",
                    "description": "Lire les logs d'un job de pipeline.",
                    "effect": "READ",
                    "risk": "LOW",
                    "incident_types": ["PIPELINE"],
                },
                {
                    "id": "retrigger_pipeline",
                    "description": "Relancer un pipeline.",
                    "effect": "WRITE",
                    "risk": "HIGH",
                    "incident_types": ["PIPELINE"],
                },
                {
                    "id": "get_image_info",
                    "description": "Lire les informations d'une image.",
                    "effect": "READ",
                    "risk": "LOW",
                    "incident_types": ["VULNERABILITY"],
                },
            ],
        }
    )
