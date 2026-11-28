"""Génération du JSON Schema versionné du contrat Event.

Régénérer après toute modification du modèle :
    python -m app.contracts.schemas
"""

import json
from pathlib import Path

from .event import Event

DOSSIER_SCHEMAS = Path(__file__).parent / "schemas"
FICHIER_SCHEMA_EVENT = DOSSIER_SCHEMAS / "event.v1.json"


def generer_schema_event() -> str:
    """Retourne le JSON Schema du modèle Event, sous forme de texte stable."""
    schema = Event.model_json_schema()
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def ecrire_schema_event() -> None:
    """Écrit le schéma dans app/contracts/schemas/event.v1.json."""
    DOSSIER_SCHEMAS.mkdir(exist_ok=True)
    FICHIER_SCHEMA_EVENT.write_text(generer_schema_event(), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    ecrire_schema_event()
    print(f"Schema ecrit : {FICHIER_SCHEMA_EVENT}")