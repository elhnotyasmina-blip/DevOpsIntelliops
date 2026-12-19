"""Contrat Event : structure du modèle."""

from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.contracts.event import Event, Severity, Source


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
        "severity",
        "message",
        "source_status",
        "raw_ref",
        "trace_id",
    ],
)
def test_champ_obligatoire_manquant_refuse(donnees_valides: dict[str, Any], champ: str) -> None:
    del donnees_valides[champ]

    with pytest.raises(ValidationError):
        Event.model_validate(donnees_valides)


def test_champs_optionnels_ont_des_valeurs_par_defaut(donnees_valides: dict[str, Any]) -> None:
    for champ in ("payload", "log_level", "flags"):
        del donnees_valides[champ]

    evenement = Event.model_validate(donnees_valides)

    assert evenement.payload == {}
    assert evenement.log_level is None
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
