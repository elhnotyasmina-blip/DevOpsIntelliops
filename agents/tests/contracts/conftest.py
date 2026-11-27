"""Fixtures partagées par tous les tests du contrat Event."""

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