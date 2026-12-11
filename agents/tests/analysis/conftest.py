"""Fixtures partagées par les tests du sous-graphe de l'Agent 2."""

from datetime import UTC, date, datetime

import pytest

from app.actions.chargement import charger_actions
from app.agents.analysis.classification.chargement import charger_classification
from app.agents.analysis.contexte import ContexteAgent2
from app.agents.analysis.correlation import DepotIncidentsMemoire
from app.agents.analysis.filtrage.chargement import charger_regles
from app.agents.analysis.idempotence import DepotIdempotenceMemoire
from app.catalogue.chargement import charger_catalogue
from app.catalogue.graphe import construire_voisins
from app.catalogue.models import Catalogue
from app.contracts.event import Event


@pytest.fixture
def evenement() -> Event:
    """Échec de pipeline du scénario A (gardé par le filtrage)."""
    return Event.model_validate(
        {
            "schema_version": "1.0",
            "id": "3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14",
            "origin_id": "gitlab:pipeline:48213",
            "timestamp": "2026-11-20T10:15:00Z",
            "collected_at": "2026-11-20T10:15:02Z",
            "source": "GITLAB",
            "component": "backend",
            "environment": "PRODUCTION",
            "event_type": "PIPELINE_FAILURE",
            "severity": "MEDIUM",
            "message": "Job unit-tests failed with exit code 1",
            "source_status": "NEW",
            "raw_ref": "inbox:3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14",
            "trace_id": "trace-48213",  # identifiant de suivi
        }
    )


@pytest.fixture
def catalogue() -> Catalogue:
    """Le vrai catalogue des composants du projet."""
    return charger_catalogue()


@pytest.fixture
def voisins(catalogue: Catalogue) -> dict[str, set[str]]:
    """Graphe des composants du vrai catalogue du projet."""
    return construire_voisins(catalogue)


@pytest.fixture
def contexte(catalogue: Catalogue, voisins: dict[str, set[str]]) -> ContexteAgent2:
    """Les vraies règles et le vrai catalogue, des mémoires vides, une date fixe."""
    return ContexteAgent2(
        regles=charger_regles(),
        deja_vus=DepotIdempotenceMemoire(),
        aujourd_hui=date(2026, 12, 2),
        incidents=DepotIncidentsMemoire(),
        voisins=voisins,
        critiques=frozenset(c.id for c in catalogue.components if c.critical),
        composants={c.id: c for c in catalogue.components},
        classification=charger_classification(),
        actions=charger_actions(),
        maintenant=datetime(2026, 12, 2, 9, 0, tzinfo=UTC),
    )
