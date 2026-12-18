"""Recherche documentaire : une question donne des passages de fiches, ou rien d'assez pertinent.

Deux recherches filtrées par type d'incident (le sens avec le vecteur dense, les mots exacts
avec BM25), fusionnées par rang (RRF). RRF fixe l'ordre ; le cosinus de chaque passage avec
la question décide qui reste (le score RRF ne dit rien de la pertinence : il y a toujours un 1er).
La recherche ne lève jamais d'exception pour une panne : l'analyse par règles doit continuer.
"""

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from qdrant_client import models

from app.catalogue.models import IncidentType

from .encodeurs import Encodeur
from .points import VECTEUR_DENSE, VECTEUR_MOTS

logger = logging.getLogger(__name__)

CANDIDATS_PAR_PASSAGE = 5
"""Chaque recherche (dense, mots) propose top_k × 5 candidats à la fusion."""


class StatutRecherche(StrEnum):
    PASSAGES_TROUVES = "passages_trouves"
    AUCUN_PASSAGE_PERTINENT = "aucun_passage_pertinent"  # lacune documentaire : fiche à écrire
    DOCUMENTATION_INDISPONIBLE = "documentation_indisponible"  # panne : Qdrant, alias, modèle


@dataclass(frozen=True)
class Passage:
    """Un morceau de fiche retrouvé, avec son cosinus avec la question (entre 0 et 1)."""

    fiche_id: str
    version: int
    section: str
    texte: str
    score: float


@dataclass(frozen=True)
class ResultatRecherche:
    statut: StatutRecherche
    passages: tuple[Passage, ...] = ()


class ClientRecherche(Protocol):
    """La partie de QdrantClient utilisée (un faux client en panne dans les tests)."""

    def query_points(self, *args: Any, **kwargs: Any) -> Any: ...


def rechercher(
    client: ClientRecherche,
    encodeur: Encodeur,
    alias: str,
    question: str,
    *,
    type_incident: IncidentType,
    top_k: int,
    seuil: float,
) -> ResultatRecherche:
    """Les passages les plus utiles pour la question, filtrés par type d'incident."""
    if not question.strip():
        raise ValueError("question vide")
    if top_k < 1:
        raise ValueError("top_k doit valoir au moins 1")
    if not 0.0 <= seuil <= 1.0:
        raise ValueError("le seuil doit être entre 0 et 1")

    try:
        points = _chercher(client, encodeur, alias, question, type_incident, top_k)
    except Exception as erreur:  # le message peut contenir l'URL ou la clé : le type seulement
        logger.warning("documentation indisponible (%s)", type(erreur).__name__)
        return ResultatRecherche(StatutRecherche.DOCUMENTATION_INDISPONIBLE)

    passages = tuple(p for p in points if p.score >= seuil)
    if not passages:
        return ResultatRecherche(StatutRecherche.AUCUN_PASSAGE_PERTINENT)
    return ResultatRecherche(StatutRecherche.PASSAGES_TROUVES, passages)


def _chercher(
    client: ClientRecherche,
    encodeur: Encodeur,
    alias: str,
    question: str,
    type_incident: IncidentType,
    top_k: int,
) -> list[Passage]:
    encodage = encodeur.question(question)
    filtre = models.Filter(
        must=[
            models.FieldCondition(
                key="types_incident", match=models.MatchValue(value=str(type_incident))
            )
        ]
    )
    candidats = top_k * CANDIDATS_PAR_PASSAGE
    reponse = client.query_points(
        alias,
        prefetch=[
            models.Prefetch(
                query=list(encodage.dense), using=VECTEUR_DENSE, filter=filtre, limit=candidats
            ),
            models.Prefetch(
                query=models.SparseVector(
                    indices=list(encodage.creux.indices), values=list(encodage.creux.valeurs)
                ),
                using=VECTEUR_MOTS,
                filter=filtre,
                limit=candidats,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=top_k,
        with_payload=True,
        with_vectors=[VECTEUR_DENSE],
    )
    return [_passage(point, encodage.dense) for point in reponse.points]


def _passage(point: Any, question: Sequence[float]) -> Passage:
    charge = point.payload
    return Passage(
        fiche_id=str(charge["fiche_id"]),
        version=int(charge["version"]),
        section=str(charge["section"]),
        texte=str(charge["texte"]),
        score=cosinus(question, point.vector[VECTEUR_DENSE]),
    )


def cosinus(a: Sequence[float], b: Sequence[float]) -> float:
    """Proximité de sens, ramenée entre 0 et 1 (un cosinus négatif compte comme 0)."""
    normes = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    if normes == 0:
        return 0.0
    produit = sum(x * y for x, y in zip(a, b, strict=True))
    return min(1.0, max(0.0, produit / normes))
