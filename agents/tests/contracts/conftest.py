"""Fixtures partagées par les tests des contrats Event et Analyse."""

from typing import Any

import pytest


@pytest.fixture
def donnees_valides() -> dict[str, Any]:
    """Exemple inspiré du rapport. Un dictionnaire neuf à chaque test."""
    return {
        "schema_version": "1.0",
        "id": "3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14",
        "origin_id": "gitlab:pipeline:48213",
        "timestamp": "2026-11-20T10:15:00Z",
        "collected_at": "2026-11-20T10:15:02Z",
        "source": "GITLAB",
        "component": "backend-api",
        "environment": "PRODUCTION",
        "event_type": "PIPELINE_FAILURE",
        "severity": "MEDIUM",
        "message": "Job unit-tests failed with exit code 1 (token=[SECRET])",
        "payload": {"pipeline_id": 48213, "branch": "main", "job": "unit-tests"},
        "log_level": "ERROR",
        "source_status": "NEW",
        "flags": [],
        "raw_ref": "inbox:3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14",
        "trace_id": "trace-48213",
    }


@pytest.fixture
def analyse_valide() -> dict[str, Any]:
    """Version 1 préliminaire (par règles) du scénario A. Un dictionnaire neuf à chaque test."""
    return {
        "schema_version": "1.0",
        "incident_id": "6a1f0c2e-5b7d-4e8a-9c3f-1d2e3f4a5b6c",
        "version": 1,
        "created_at": "2026-11-20T10:15:05Z",
        "trace_id": "trace-48213",
        "config_version": 1,
        "title": "Échec des tests unitaires du backend",
        "type": "pipeline",
        "environment": "PRODUCTION",
        "components": ["backend"],
        "event_ids": ["3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14"],
        "stats": {
            "events_count": 1,
            "first_seen": "2026-11-20T10:15:00Z",
            "last_seen": "2026-11-20T10:15:00Z",
        },
        "criticality": "HIGH",
        "source_severity": "MEDIUM",
        "criticality_reasons": [{"factor": "critical_component", "effect": 1}],
        "analysis_status": "preliminary",
        "method": "rule",
        "confidence": None,
        "changes_from_previous": None,
        "summary": "Le job unit-tests du pipeline backend a échoué (exit code 1).",
        "probable_cause": "Un test unitaire échoue.",
        "evidence": ["exit code 1 dans le job unit-tests"],
        "human_review_required": False,
        "recommended_action": {
            "action_id": "get_job_logs",
            "target": "backend",
            "justification": "Lire les logs du job pour trouver le test en échec.",
            "risk": "LOW",
            "requires_approval": False,
        },
    }
