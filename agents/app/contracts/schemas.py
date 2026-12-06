"""Génération des JSON Schema versionnés des contrats (Event, Analyse).

Régénérer après toute modification d'un modèle :
    python -m app.contracts.schemas
"""

import json
from pathlib import Path

from pydantic import BaseModel

from .analyse import Analyse
from .event import Event

DOSSIER_SCHEMAS = Path(__file__).parent / "schemas"
DOSSIER_EXEMPLES = DOSSIER_SCHEMAS / "exemples"
FICHIER_SCHEMA_EVENT = DOSSIER_SCHEMAS / "event.v1.json"
FICHIER_SCHEMA_ANALYSE = DOSSIER_SCHEMAS / "analyse.v1.json"

CONTRATS: dict[Path, type[BaseModel]] = {
    FICHIER_SCHEMA_EVENT: Event,
    FICHIER_SCHEMA_ANALYSE: Analyse,
}


def generer_schema(modele: type[BaseModel]) -> str:
    """Retourne le JSON Schema d'un modèle, sous forme de texte stable."""
    schema = modele.model_json_schema()
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def ecrire_schemas() -> None:
    """Écrit le schéma de chaque contrat dans app/contracts/schemas/."""
    DOSSIER_SCHEMAS.mkdir(exist_ok=True)
    for fichier, modele in CONTRATS.items():
        fichier.write_text(generer_schema(modele), encoding="utf-8", newline="\n")
        print(f"Schema ecrit : {fichier.name}")


if __name__ == "__main__":
    ecrire_schemas()
