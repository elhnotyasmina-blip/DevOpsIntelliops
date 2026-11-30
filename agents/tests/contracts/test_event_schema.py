"""Contrat Event : le JSON Schema versionné reste identique au modèle."""

import json

from app.contracts.event import Event
from app.contracts.schemas import FICHIER_SCHEMA_EVENT, generer_schema


def test_schema_versionne_identique_au_modele() -> None:
    schema_versionne = FICHIER_SCHEMA_EVENT.read_text(encoding="utf-8")

    assert schema_versionne == generer_schema(Event), (
        "Le modèle Event a changé mais pas son schéma. "
        "Régénère-le avec : python -m app.contracts.schemas"
    )


def test_schema_exige_la_source() -> None:
    schema = json.loads(generer_schema(Event))

    assert "source" in schema["required"]
