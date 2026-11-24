"""Contrat Evenement : listes fermées de valeurs """

import pytest

from app.contracts.event import Environment, EventType, Flag, Severity, Source, Status


def test_sources_autorisees() -> None:
    assert {s.value for s in Source} == {
        "gitlab",
        "jenkins",
        "trivy",
        "sonarqube",
        "zap",
        "docker",
        "kubernetes",
        "prometheus",
        "system_logs",
    }


def test_types_evenement_autorises() -> None:
    assert {t.value for t in EventType} == {
        "PIPELINE_FAILURE",
        "VULNERABILITY",
        "SERVICE_DOWN",
        "CONTAINER_RESTART",
        "RESOURCE_ALERT",
        "AUTH_FAILED",
        "CODE_QUALITY",
        "SECURITY_FINDING",
        "UNKNOWN",
    }


def test_gravites_autorisees() -> None:
    assert {g.value for g in Severity} == {"INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"}


def test_environnements_autorises() -> None:
    assert {e.value for e in Environment} == {
        "production",
        "staging",
        "development",
        "test",
        "unknown",
    }


def test_statuts_autorises() -> None:
    assert {s.value for s in Status} == {"NEW", "FIRING", "RESOLVED"}


def test_flags_autorises() -> None:
    assert {f.value for f in Flag} == {"SUSPECTED_INJECTION", "TRUNCATED"}


def test_un_membre_est_aussi_une_chaine() -> None:
    assert Severity.HIGH == "HIGH"
    assert isinstance(Source.GITLAB, str)


def test_valeur_hors_liste_refusee() -> None:
    with pytest.raises(ValueError):
        Source("github")