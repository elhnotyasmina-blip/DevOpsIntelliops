"""Analyse par la règle : la version 1 de l'analyse d'un incident, sans LLM."""

from datetime import datetime

from ...actions.construction import ActionRefusee, construire_action
from ...actions.models import CatalogueActions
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
from ...contracts.event import Event
from .classification.moteur import ResultatClassification
from .classification.routage import Route
from .correlation import Incident

MAX_COMPOSANTS = 10
"""Limite du champ components de l'Analyse."""

RESUME_SANS_REGLE = "Cas non reconnu par les règles : analyse détaillée (RAG + LLM) en cours."


def statut_v1(route: Route, criticite: Criticality) -> AnalysisStatus | None:
    """COMPLETE si la règle suffit ; PRELIMINARY si le LLM est prévu pour un incident grave ;
    None sinon (LOW ou MEDIUM : on attend le LLM)."""
    if route is Route.REGLE:
        return AnalysisStatus.COMPLETE
    if criticite.au_moins(Criticality.HIGH):
        return AnalysisStatus.PRELIMINARY
    return None


def proposer_action(
    resultat: ResultatClassification,
    evenement: Event,
    type_incident: IncidentType,
    statut: AnalysisStatus,
    actions: CatalogueActions,
    cibles_connues: frozenset[str],
) -> tuple[RecommendedAction | None, str | None]:
    """L'action de la règle, vérifiée par le catalogue ; sinon None et la raison (pour evidence)."""
    action_id = resultat.diagnostic.action
    if action_id is None:
        return None, None
    try:
        action = construire_action(
            actions,
            cibles_connues,
            action_id,
            evenement.component,
            resultat.diagnostic.cause,
            type_incident,
        )
    except ActionRefusee as erreur:
        return None, f"action {action_id} non proposée : {erreur}"
    if statut is AnalysisStatus.PRELIMINARY and action.requires_approval:
        return None, f"action {action_id} non proposée : approbation demandée avec l'analyse finale"
    return action, None


def construire_analyse_regle(
    *,
    evenement: Event,
    incident: Incident,
    criticite: Criticality,
    raisons: tuple[CriticalityReason, ...],
    type_incident: IncidentType,
    resultat: ResultatClassification | None,
    route: Route,
    actions: CatalogueActions,
    cibles_connues: frozenset[str],
    config_version: int,
    maintenant: datetime,
) -> Analyse | None:
    """Version 1 de l'analyse par la règle, ou None si on attend le LLM."""
    statut = statut_v1(route, criticite)
    if statut is None:
        return None

    action, refus = None, None
    evidence: list[str] = []
    if resultat is not None:
        evidence.append(
            f"règle {resultat.regle_id} v{resultat.regle_version} "
            f"(fichier v{resultat.version_fichier}) : {resultat.source}"
        )
        action, refus = proposer_action(
            resultat, evenement, type_incident, statut, actions, cibles_connues
        )
    if refus is not None:
        evidence.append(refus)

    composants = tuple(sorted(incident.composants))[:MAX_COMPOSANTS]
    return Analyse(
        schema_version="1.0",
        incident_id=incident.id,
        version=1,
        created_at=maintenant,
        trace_id=evenement.trace_id.strip() or str(evenement.id),
        config_version=config_version,
        title=f"{type_incident.value} sur {evenement.component}",
        type=type_incident,
        environment=incident.environment,
        components=composants,
        event_ids=tuple(incident.event_ids),
        stats=Stats(
            events_count=sum(incident.occurrences.values()),
            first_seen=incident.first_seen,
            last_seen=incident.last_seen,
        ),
        criticality=criticite,
        source_severity=evenement.severity,
        criticality_reasons=raisons,
        analysis_status=statut,
        method=Method.RULE,
        summary=resultat.diagnostic.cause if resultat is not None else RESUME_SANS_REGLE,
        probable_cause=resultat.diagnostic.cause if resultat is not None else None,
        evidence=tuple(evidence),
        confidence=resultat.diagnostic.confiance if resultat is not None else None,
        human_review_required=False,
        recommended_action=action,
    )
