"""Points : chaque morceau de fiche devient un point Qdrant (2 vecteurs + texte + métadonnées).

Le texte voyage avec ses vecteurs : quand la recherche retrouve un point, son texte part
dans le prompt du LLM. Les métadonnées servent au filtre (types d'incident) et à la trace
(quelle fiche, quelle version, quelle section).
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid5

from qdrant_client import models

from .encodeurs import Encodeur
from .fiches import Fiche, Morceau

VECTEUR_DENSE = "dense"
"""Nom du vecteur du sens dans la collection."""

VECTEUR_MOTS = "bm25"
"""Nom du vecteur des mots exacts dans la collection."""

ESPACE_IDS = UUID("6f1d5c3a-2b8e-4f7a-9c1d-0e5b8a7f3c21")
"""Espace de noms fixe des identifiants : ne jamais le changer (les ids changeraient tous)."""


def identifiant(morceau: Morceau) -> str:
    """UUID stable : le même morceau (fiche, section) a toujours le même identifiant."""
    return str(uuid5(ESPACE_IDS, f"{morceau.fiche_id}/{morceau.section}"))


def charge_utile(morceau: Morceau) -> dict[str, Any]:
    """Le payload : le texte (pour le prompt) et les métadonnées (filtre et trace)."""
    return {
        "fiche_id": morceau.fiche_id,
        "version": morceau.version,
        "section": morceau.section,
        "texte": morceau.texte,
        "types_incident": [str(t) for t in morceau.types_incident],
    }


def construire_points(fiches: Sequence[Fiche], encodeur: Encodeur) -> list[models.PointStruct]:
    """Encode tous les morceaux en un seul lot, puis construit un point par morceau."""
    morceaux = [morceau for fiche in fiches for morceau in fiche.morceaux]
    if not morceaux:
        return []
    encodages = encodeur.documents([m.texte for m in morceaux])
    return [
        models.PointStruct(
            id=identifiant(morceau),
            vector={
                VECTEUR_DENSE: list(encodage.dense),
                VECTEUR_MOTS: models.SparseVector(
                    indices=list(encodage.creux.indices), values=list(encodage.creux.valeurs)
                ),
            },
            payload=charge_utile(morceau),
        )
        for morceau, encodage in zip(morceaux, encodages, strict=True)
    ]
