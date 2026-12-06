"""Évaluation de l'empreinte sur un jeu de paires annotées à la main."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from app.agents.analysis.empreinte import gabarit

FICHIER = Path(__file__).parent / "donnees" / "paires_empreinte.yaml"
PAIRES: list[dict[str, Any]] = yaml.safe_load(FICHIER.read_text(encoding="utf-8"))
LIMITE = pytest.mark.xfail(reason="limite connue de la regex", strict=True)


@pytest.mark.parametrize(
    "paire",
    [pytest.param(p, id=p["nom"], marks=LIMITE if p.get("limite") else ()) for p in PAIRES],
)
def test_paire_annotee(paire: dict[str, Any]) -> None:
    premier, second = gabarit(paire["a"]), gabarit(paire["b"])

    assert (premier == second) is paire["meme"], (premier, second)
