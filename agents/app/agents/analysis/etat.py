"""État du sous-graphe de l'Agent 2 (un fil par événement)."""

from typing import NotRequired, TypedDict
from uuid import UUID

from ...catalogue.models import IncidentType
from ...contracts.analyse import Analyse, Criticality, CriticalityReason
from ...contracts.event import Event
from .classification.moteur import ResultatClassification
from .classification.routage import Route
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
    type_incident: NotRequired[IncidentType]  # type d'incident
    classification: NotRequired[ResultatClassification | None]  # classification (None : inconnu)
    route: NotRequired[Route]  # classification (routage)
    analyse: NotRequired[Analyse]  # analyse par la règle (v1)
    analyse_llm: NotRequired[Analyse]  # analyse par le LLM (v1, ou v2 après une préliminaire)
