"""Contrat Event : structure du modèle."""

from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.contracts.event import Event, Severity, Source


@pytest.fixture
def donnees_valides() -> dict[str, Any]:
    """Exemple inspiré du rapport. Un dictionnaire neuf à chaque test."""
    return {
        "schema_version": "1.0",
        "id": "3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14",
        "origin_id": "gitlab:pipeline:48213",
        "timestamp": "2026-11-20T10:15:00Z",
        "collected_at": "2026-11-20T10:15:02Z",
        "source": "gitlab",
        "component": "backend-api",
        "environment": "production",
        "event_type": "PIPELINE_FAILURE",
        "severity": "MEDIUM",
        "message": "Job unit-tests failed with exit code 1 (token=[SECRET])",
        "details": {"pipeline_id": 48213, "branch": "main", "job": "unit-tests"},
        "status": "NEW",
        "flags": [],
        "raw_ref": "inbox:3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14",
        "trace_id": "trace-48213",
    }


def test_exemple_du_rapport_est_valide(donnees_valides: dict[str, Any]) -> None:
    evenement = Event.model_validate(donnees_valides)

    assert evenement.source is Source.GITLAB
    assert evenement.severity is Severity.MEDIUM
    assert isinstance(evenement.id, UUID)


@pytest.mark.parametrize(
    "champ",
    [
        "schema_version",
        "id",
        "origin_id",
        "timestamp",
        "collected_at",
        "source",
        "component",
        "environment",
        "event_type",
        "message",
        "status",
        "raw_ref",
        "trace_id",
    ],
)
def test_champ_obligatoire_manquant_refuse(donnees_valides: dict[str, Any], champ: str) -> None:
    del donnees_valides[champ]

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


def test_champs_optionnels_ont_des_valeurs_par_defaut(donnees_valides: dict[str, Any]) -> None:
    for champ in ("severity", "details", "flags"):
        del donnees_valides[champ]

    evenement = Event.model_validate(donnees_valides)

    assert evenement.severity is None
    assert evenement.details == {}
    assert evenement.flags == []


def test_valeur_hors_liste_refusee_dans_le_modele(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["source"] = "github"

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


def test_version_de_schema_inconnue_refusee(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["schema_version"] = "2.0"

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


def test_champ_inconnu_ignore(donnees_valides: dict[str, Any]) -> None:
    donnees_valides["champ_futur"] = "valeur"

    evenement = Event.model_validate(donnees_valides)

    assert not hasattr(evenement, "champ_futur")


def test_evenement_est_immuable(donnees_valides: dict[str, Any]) -> None:
    evenement = Event.model_validate(donnees_valides)

    with pytest.raises(ValidationError):
        evenement.message = "modifié"  # type: ignore[misc]


def test_aller_retour_json_sans_perte(donnees_valides: dict[str, Any]) -> None:
    evenement = Event.model_validate(donnees_valides)

    assert Event.model_validate_json(evenement.model_dump_json()) == evenement