"""Contrat Event : listes fermées de valeurs """

import pytest

from app.contracts.event import Environment, EventType, Flag, Severity, Source, SourceStatus


def test_sources_autorisees() -> None:
    assert {s.value for s in Source} == {
        "GITLAB",
        "JENKINS",
        "SONARQUBE",
        "TRIVY",
        "ZAP",
        "DOCKER",
        "KUBERNETES",
        "PROMETHEUS",
        "LINUX_LOGS",
    }


def test_types_evenement_autorises() -> None:
    assert {t.value for t in EventType} == {
        "PIPELINE_FAILURE",
        "VULNERABILITY",
        "SECURITY_FINDING",
        "QUALITY_ISSUE",
        "CONTAINER_FAILURE",
        "SERVICE_DOWN",
        "METRIC_ALERT",
        "AUTH_FAILED",
        "LOG",
        "UNKNOWN",
    }


def test_gravites_autorisees() -> None:
    assert {g.value for g in Severity} == {
        "INFO",
        "LOW",
        "MEDIUM",
        "HIGH",
        "CRITICAL",
        "UNKNOWN",
}


def test_environnements_autorises() -> None:
        assert {e.value for e in Environment} == {
        "DEVELOPMENT",
        "TEST",
        "STAGING",
        "PRODUCTION",
        "UNKNOWN",
    }


def test_statuts_source_autorises() -> None:
    assert {s.value for s in SourceStatus} == {"NEW", "FIRING", "RESOLVED"}


def test_flags_autorises() -> None:
    assert {f.value for f in Flag} == {
        "SUSPECTED_INJECTION",
        "TRUNCATED",
        "SECRET_REDACTED",
        "TIMESTAMP_ESTIMATED",
    }


def test_un_membre_est_aussi_une_chaine() -> None:
    assert Severity.HIGH == "HIGH"
    assert isinstance(Source.GITLAB, str)


def test_valeur_hors_liste_refusee() -> None:
    with pytest.raises(ValueError):
        Source("gitlab")