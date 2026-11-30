"""Contrat Analyse : JSON Schema versionné et exemples publiés."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.contracts.analyse import Analyse
from app.contracts.schemas import DOSSIER_EXEMPLES, FICHIER_SCHEMA_ANALYSE, generer_schema

EXEMPLES = sorted(DOSSIER_EXEMPLES.glob("analyse.*.json"))


def lire_json(chemin: Path) -> dict[str, Any]:
    donnees: dict[str, Any] = json.loads(chemin.read_text(encoding="utf-8"))
    return donnees


def test_schema_versionne_identique_au_modele() -> None:
    schema_versionne = FICHIER_SCHEMA_ANALYSE.read_text(encoding="utf-8")

    assert schema_versionne == generer_schema(Analyse), (
        "Le modèle Analyse a changé mais pas son schéma. "
        "Régénère-le avec : python -m app.contracts.schemas"
    )


def test_les_trois_exemples_existent() -> None:
    assert [chemin.name for chemin in EXEMPLES] == [
        "analyse.v1.preliminary.json",
        "analyse.v2.complete.json",
        "analyse.v2.degraded.json",
    ]


@pytest.mark.parametrize("chemin", EXEMPLES, ids=lambda chemin: chemin.name)
def test_exemple_accepte_par_le_modele(chemin: Path) -> None:
    Analyse.model_validate(lire_json(chemin))
