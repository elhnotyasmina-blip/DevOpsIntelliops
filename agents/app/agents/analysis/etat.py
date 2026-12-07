"""État du sous-graphe de l'Agent 2 (un fil par événement)."""

from typing import NotRequired, TypedDict
from uuid import UUID

from ...contracts.analyse import Analyse, Criticality, CriticalityReason
from ...contracts.event import Event
from .correlation import Action
from .filtrage.moteur import ResultatFiltrage


class EtatAgent2(TypedDict):
    """État du sous-graphe de l'Agent 2 pour un événement.

    Chaque clé est écrite par un seul nœud.
    """

    # Entrée du sous-graphe (écrite par l'Agent 1), jamais modifiée
    evenement: Event

    # Écrites au fil du traitement (absentes tant que le nœud n'est pas passé)
    deja_traite: NotRequired[bool]  # idempotence
    empreinte: NotRequired[str]  # empreinte
    filtrage: NotRequired[ResultatFiltrage]  # filtrage
    correlation: NotRequired[Action]  # corrélation
    incident_id: NotRequired[UUID]  # corrélation
    criticite: NotRequired[Criticality]  # criticité
    raisons_criticite: NotRequired[tuple[CriticalityReason, ...]]  # criticité
    analyse: NotRequired[Analyse]  # analyse
