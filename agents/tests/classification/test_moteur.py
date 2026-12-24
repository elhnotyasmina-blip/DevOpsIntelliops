"""Tests du moteur de classification."""

from typing import Any

import pytest

from app.agents.analysis.classification.chargement import charger_classification
from app.agents.analysis.classification.models import FichierClassification
from app.agents.analysis.classification.moteur import classifier
from app.catalogue.models import IncidentType
from app.contracts.event import Event


def creer_evenement(**champs: Any) -> Event:
    """Un événement valide ; on change seulement les champs utiles au test."""
    donnees: dict[str, Any] = {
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
        "trace_id": "trace-48213",
    }
    donnees.update(champs)
    return Event.model_validate(donnees)


@pytest.fixture
def regles() -> FichierClassification:
    """Une règle précise (message) avant une règle générale (type)."""
    return FichierClassification.model_validate(
        {
            "version": 1,
            "revision": 4,
            "regles": [
                {
                    "id": "C-001",
                    "version": 2,
                    "si": {
                        "incident_types": ["INFRASTRUCTURE"],
                        "message_contient": "too many clients already",
                    },
                    "alors": {
                        "cause": "Connexions à la base saturées.",
                        "action": "get_container_logs",
                        "justification": "Les logs montrent les connexions.",
                        "confiance": 0.9,
                    },
                    "source": "Documentation PostgreSQL",
                },
                {
                    "id": "C-002",
                    "version": 1,
                    "si": {"incident_types": ["PIPELINE"], "event_type": "PIPELINE_FAILURE"},
                    "alors": {
                        "cause": "Échec d'un job du pipeline.",
                        "action": "get_job_logs",
                        "justification": "Les logs du job montrent l'erreur.",
                        "confiance": 0.8,
                    },
                    "source": "Documentation GitLab CI/CD, logs des jobs",
                },
            ],
        }
    )


def test_regle_par_type(regles: FichierClassification) -> None:
    resultat = classifier(creer_evenement(), IncidentType.PIPELINE, regles)

    assert resultat is not None
    assert resultat.regle_id == "C-002"
    assert resultat.diagnostic.action == "get_job_logs"


def test_regle_par_message_sans_tenir_compte_des_majuscules(
    regles: FichierClassification,
) -> None:
    evenement = creer_evenement(
        event_type="CONTAINER_FAILURE", message="FATAL: sorry, TOO MANY CLIENTS ALREADY"
    )

    resultat = classifier(evenement, IncidentType.INFRASTRUCTURE, regles)

    assert resultat is not None
    assert resultat.regle_id == "C-001"


def test_premiere_regle_qui_correspond_gagne(regles: FichierClassification) -> None:
    """Deux règles correspondent au même incident : celle écrite en premier gagne."""
    evenement = creer_evenement(event_type="PIPELINE_FAILURE", message="too many clients already")
    regle_generale = regles.regles[1]
    regle_precise = regle_generale.model_copy(
        update={
            "id": "C-003",
            "si": regle_generale.si.model_copy(update={"message_contient": "too many clients"}),
        }
    )
    fichier = regles.model_copy(update={"regles": (regle_precise, regle_generale)})

    resultat = classifier(evenement, IncidentType.PIPELINE, fichier)

    assert resultat is not None
    assert resultat.regle_id == "C-003"


def test_regle_ignoree_hors_de_ses_types(regles: FichierClassification) -> None:
    """Le message de C-001 est là, mais l'incident est PIPELINE : C-001 est ignorée,
    sinon on proposerait get_container_logs, interdite pour un pipeline."""
    evenement = creer_evenement(message="Migration failed: too many clients already")

    resultat = classifier(evenement, IncidentType.PIPELINE, regles)

    assert resultat is not None
    assert resultat.regle_id == "C-002"
    assert resultat.diagnostic.action == "get_job_logs"


def test_cas_inconnu_donne_none(regles: FichierClassification) -> None:
    """Aucune règle : None, l'analyse passera au RAG + LLM."""
    evenement = creer_evenement(event_type="SERVICE_DOWN", message="Health check failed")

    assert classifier(evenement, IncidentType.BACKEND, regles) is None


def test_trace_de_la_regle(regles: FichierClassification) -> None:
    """On garde de quelle règle, de quelle version et de quel fichier vient le diagnostic."""
    evenement = creer_evenement(message="too many clients already")

    resultat = classifier(evenement, IncidentType.INFRASTRUCTURE, regles)

    assert resultat is not None
    assert (resultat.regle_id, resultat.regle_version, resultat.revision_fichier) == (
        "C-001",
        2,
        4,
    )
    assert resultat.source == "Documentation PostgreSQL"
    assert resultat.diagnostic.confiance == 0.9


def test_fichier_du_projet_reconnait_postgresql_sature() -> None:
    """Bout en bout : le vrai fichier des règles reconnaît le message réel de PostgreSQL."""
    evenement = creer_evenement(
        source="DOCKER",
        component="postgres",
        event_type="CONTAINER_FAILURE",
        message="FATAL:  sorry, too many clients already",
    )

    resultat = classifier(evenement, IncidentType.INFRASTRUCTURE, charger_classification())

    assert resultat is not None
    assert resultat.regle_id == "C-001"
