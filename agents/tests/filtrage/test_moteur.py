"""Tests du moteur de filtrage (cas 1 à 10 de l'étape 3)."""

from datetime import date
from typing import Any

import pytest

from app.agents.analysis.filtrage.models import Decision, FichierRegles
from app.agents.analysis.filtrage.moteur import MOTIF_DEFAUT, MOTIF_KEV, filtrer
from app.contracts.event import Event

UN_JOUR = date(2026, 12, 1)


def creer_evenement(**champs: Any) -> Event:
    """Un événement valide qu'aucune règle ne vise ; on change seulement les champs utiles."""
    donnees: dict[str, Any] = {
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
        "message": "Job unit-tests failed with exit code 1",
        "source_status": "NEW",
        "raw_ref": "inbox:3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14",
        "trace_id": "trace-48213",
    }
    donnees.update(champs)
    return Event.model_validate(donnees)


@pytest.fixture
def regles() -> FichierRegles:
    """Trois règles : une protection, la politique INFO, une exception temporaire."""
    return FichierRegles.model_validate(
        {
            "version": 1,
            "regles": [
                {
                    "id": "F-001",
                    "version": 1,
                    "si": {"event_type": "AUTH_FAILED"},
                    "alors": "RETENIR",
                    "motif": "Événement de sécurité, toujours analysé",
                },
                {
                    "id": "F-010",
                    "version": 1,
                    "si": {"severity": "INFO"},
                    "alors": "ECARTER",
                    "motif": "Événement informatif, sans action attendue",
                },
                {
                    "id": "F-020",
                    "version": 1,
                    "si": {"environment": "TEST", "event_type": "SERVICE_DOWN"},
                    "alors": "ECARTER",
                    "motif": "Maintenance de l'environnement de test",
                    "expire_le": "2026-12-31",
                },
            ],
        }
    )


def test_info_ecarte_avec_trace(regles: FichierRegles) -> None:
    resultat = filtrer(creer_evenement(event_type="LOG", severity="INFO"), regles, UN_JOUR)
    assert resultat.decision == Decision.ECARTER
    assert resultat.regle_id == "F-010"
    assert resultat.regle_version == 1
    assert resultat.version_fichier == 1


def test_premiere_regle_gagne(regles: FichierRegles) -> None:
    evenement = creer_evenement(event_type="AUTH_FAILED", severity="INFO")
    resultat = filtrer(evenement, regles, UN_JOUR)
    assert resultat.decision == Decision.RETENIR
    assert resultat.regle_id == "F-001"


def test_aucune_regle_retenu_par_defaut(regles: FichierRegles) -> None:
    evenement = creer_evenement(event_type="SERVICE_DOWN", severity="HIGH")
    resultat = filtrer(evenement, regles, UN_JOUR)
    assert resultat.decision == Decision.RETENIR
    assert resultat.regle_id is None
    assert resultat.motif == MOTIF_DEFAUT


def test_kev_jamais_ecarte(regles: FichierRegles) -> None:
    evenement = creer_evenement(
        environment="TEST", event_type="SERVICE_DOWN", payload={"kev": True}
    )
    resultat = filtrer(evenement, regles, UN_JOUR)
    assert resultat.decision == Decision.RETENIR
    assert resultat.regle_id is None
    assert resultat.motif == MOTIF_KEV


def test_kev_en_texte_n_est_pas_kev(regles: FichierRegles) -> None:
    evenement = creer_evenement(
        environment="TEST", event_type="SERVICE_DOWN", payload={"kev": "true"}
    )
    assert filtrer(evenement, regles, UN_JOUR).regle_id == "F-020"


@pytest.mark.parametrize(
    ("aujourd_hui", "decision"),
    [
        (date(2026, 12, 31), Decision.ECARTER),
        (date(2027, 1, 1), Decision.RETENIR),
    ],
)
def test_regle_expiree_ignoree(
    regles: FichierRegles, aujourd_hui: date, decision: Decision
) -> None:
    evenement = creer_evenement(environment="TEST", event_type="SERVICE_DOWN")
    assert filtrer(evenement, regles, aujourd_hui).decision == decision


def test_toutes_les_conditions_requises(regles: FichierRegles) -> None:
    evenement = creer_evenement(environment="PRODUCTION", event_type="SERVICE_DOWN")
    assert filtrer(evenement, regles, UN_JOUR).regle_id is None


def test_message_contient_ignore_les_majuscules() -> None:
    fichier = FichierRegles.model_validate(
        {
            "version": 1,
            "regles": [
                {
                    "id": "F-030",
                    "version": 1,
                    "si": {"message_contient": "maintenance"},
                    "alors": "ECARTER",
                    "motif": "Maintenance planifiée",
                }
            ],
        }
    )
    evenement = creer_evenement(message="MAINTENANCE planifiée du cluster")
    assert filtrer(evenement, fichier, UN_JOUR).regle_id == "F-030"


def test_fichier_sans_regle_retient() -> None:
    fichier = FichierRegles.model_validate({"version": 1, "regles": []})
    resultat = filtrer(creer_evenement(severity="INFO"), fichier, UN_JOUR)
    assert resultat.decision == Decision.RETENIR
    assert resultat.motif == MOTIF_DEFAUT