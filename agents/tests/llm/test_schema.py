"""Tests du schéma de sortie envoyé au LLM."""

import pytest
from pydantic import ValidationError

from app.actions.models import CatalogueActions
from app.agents.analysis.llm.schema import (
    AUCUNE_ACTION,
    DiagnosticLLM,
    actions_permises,
    schema_pour,
)
from app.catalogue.models import IncidentType


@pytest.fixture
def catalogue() -> CatalogueActions:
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


def test_actions_permises_seulement_celles_du_type(catalogue: CatalogueActions) -> None:
    assert actions_permises(catalogue, IncidentType.PIPELINE) == [
        "get_job_logs",
        "retrigger_pipeline",
    ]


def test_le_schema_ne_propose_que_les_actions_du_type_et_aucune(
    catalogue: CatalogueActions,
) -> None:
    schema = schema_pour(catalogue, IncidentType.PIPELINE)

    assert schema["properties"]["action_recommandee"]["enum"] == [
        "get_job_logs",
        "retrigger_pipeline",
        AUCUNE_ACTION,
    ]


def test_type_sans_action_seulement_aucune(catalogue: CatalogueActions) -> None:
    schema = schema_pour(catalogue, IncidentType.BACKEND)

    assert schema["properties"]["action_recommandee"]["enum"] == [AUCUNE_ACTION]


def test_deux_schemas_ne_se_melangent_pas(catalogue: CatalogueActions) -> None:
    schema_pour(catalogue, IncidentType.PIPELINE)
    schema = schema_pour(catalogue, IncidentType.VULNERABILITY)

    assert schema["properties"]["action_recommandee"]["enum"] == ["get_image_info", AUCUNE_ACTION]


def test_schema_compatible_avec_le_mode_strict(catalogue: CatalogueActions) -> None:
    schema = schema_pour(catalogue, IncidentType.PIPELINE)

    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])


def test_le_diagnostic_accepte_une_reponse_complete() -> None:
    diagnostic = DiagnosticLLM.model_validate(
        {
            "cause_probable": "DATABASE_URL pointe vers localhost au lieu de postgres.",
            "preuves": ["connection refused localhost:5432"],
            "action_recommandee": "aucune",
            "justification_action": None,
            "action_hors_catalogue": "Corriger DATABASE_URL dans .gitlab-ci.yml.",
        }
    )

    assert diagnostic.action_recommandee == AUCUNE_ACTION


def test_le_diagnostic_refuse_un_champ_inconnu() -> None:
    with pytest.raises(ValidationError):
        DiagnosticLLM.model_validate(
            {
                "cause_probable": None,
                "preuves": [],
                "action_recommandee": "aucune",
                "justification_action": None,
                "action_hors_catalogue": None,
                "confiance": 0.99,
            }
        )
