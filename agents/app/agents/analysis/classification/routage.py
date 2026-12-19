"""Routage de l'Agent 2 : la règle suffit-elle, ou faut-il le RAG + LLM ?"""

from enum import StrEnum

from .moteur import ResultatClassification

SEUIL_REGLE = 0.8
"""Confiance minimale pour qu'une règle suffise seule (valeur de départ, à calibrer)."""


class Route(StrEnum):
    """Suite du traitement après la classification."""

    REGLE = "REGLE"  # cas connu et sûr : analyse par la règle, sans LLM
    LLM = "LLM"  # cas inconnu ou règle peu sûre : RAG + LLM (la règle reste en repli)


def choisir_route(resultat: ResultatClassification | None, seuil: float = SEUIL_REGLE) -> Route:
    """REGLE si une règle a correspondu avec une confiance >= seuil, sinon LLM."""
    if resultat is not None and resultat.diagnostic.confiance >= seuil:
        return Route.REGLE
    return Route.LLM
