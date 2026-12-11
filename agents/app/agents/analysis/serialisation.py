"""Sérialisation des points de reprise (checkpoints) du sous-graphe de l'Agent 2."""

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from ...catalogue.models import IncidentType
from ...contracts.analyse import (
    Analyse,
    AnalysisStatus,
    Criticality,
    CriticalityReason,
    Method,
    RecommendedAction,
    Stats,
)
from ...contracts.event import Environment, Event, EventType, Flag, Severity, Source, SourceStatus
from .classification.models import Diagnostic
from .classification.moteur import ResultatClassification
from .classification.routage import Route
from .correlation import Action
from .filtrage.models import Decision
from .filtrage.moteur import ResultatFiltrage

TYPES_DE_L_ETAT: tuple[type, ...] = (
    Event,
    Source,
    Environment,
    EventType,
    Severity,
    SourceStatus,
    Flag,
    ResultatFiltrage,
    Decision,
    Action,
    Criticality,
    CriticalityReason,
    IncidentType,
    ResultatClassification,
    Diagnostic,
    Route,
    Analyse,
    Stats,
    AnalysisStatus,
    Method,
    RecommendedAction,
)
"""Seuls types que la relecture d'un point de reprise a le droit de recréer."""


def creer_serialiseur() -> JsonPlusSerializer:
    """Sérialiseur strict : tout type absent de TYPES_DE_L_ETAT est refusé à la relecture."""
    return JsonPlusSerializer(allowed_msgpack_modules=TYPES_DE_L_ETAT)
