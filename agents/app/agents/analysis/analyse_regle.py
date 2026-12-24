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
    RagStatus,
    RecommendedAction,
    Stats,
)
from ...contracts.event import Event, EventType
from .classification.moteur import ResultatClassification
from .classification.routage import Route
from .correlation import Incident

MAX_COMPOSANTS = 10
"""Limite du champ components de l'Analyse."""

LIBELLES: dict[EventType, str] = {
    EventType.PIPELINE_FAILURE: "Échec de pipeline",
    EventType.VULNERABILITY: "Vulnérabilité",
    EventType.SECURITY_FINDING: "Problème de sécurité",
    EventType.QUALITY_ISSUE: "Problème de qualité",
    EventType.CONTAINER_FAILURE: "Panne de conteneur",
    EventType.SERVICE_DOWN: "Service indisponible",
    EventType.METRIC_ALERT: "Alerte de métrique",
    EventType.AUTH_FAILED: "Échecs d'authentification",
    EventType.LOG: "Erreur dans les logs",
    EventType.UNKNOWN: "Événement non identifié",
}
"""Libellé lisible de chaque type d'événement, pour le titre de l'analyse."""

SANS_REGLE = "Cas non reconnu par les règles."
SUITE_LLM = "Analyse détaillée (RAG + LLM) en cours."


def titre(evenement: Event, incident: Incident) -> str:
    """Ce qui se passe et où : « Échec de pipeline sur backend (PRODUCTION) »."""
    return f"{LIBELLES[evenement.event_type]} sur {evenement.component} ({incident.environment})"


def resume(
    incident: Incident,
    criticite: Criticality,
    statut: AnalysisStatus,
    resultat: ResultatClassification | None,
) -> str:
    """La situation : combien d'événements, depuis quand, quelle gravité, et la suite."""
    nombre = sum(incident.occurrences.values())
    evenements = "1 événement" if nombre == 1 else f"{nombre} événements"
    phrases = [
        f"{evenements} depuis le {incident.first_seen:%Y-%m-%d %H:%M} UTC, criticité {criticite}."
    ]
    if resultat is None:
        phrases.append(SANS_REGLE)
    if statut is AnalysisStatus.PRELIMINARY:
        phrases.append(SUITE_LLM)
    return " ".join(phrases)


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
    justification = resultat.diagnostic.justification
    if action_id is None or justification is None:  # toujours ensemble (modèle Diagnostic)
        return None, None
    try:
        action = construire_action(
            actions,
            cibles_connues,
            action_id,
            evenement.component,
            justification,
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
            f"Règle {resultat.regle_id} (v{resultat.regle_version}). Référence : {resultat.source}"
        )
        action, refus = proposer_action(
            resultat, evenement, type_incident, statut, actions, cibles_connues
        )
    if refus is not None:
        evidence.append(refus)

    composants = tuple(sorted(incident.composants))[:MAX_COMPOSANTS]
    return Analyse(
        schema_version="1.1",
        incident_id=incident.id,
        version=1,
        created_at=maintenant,
        trace_id=evenement.trace_id.strip() or str(evenement.id),
        config_version=config_version,
        title=titre(evenement, incident),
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
        summary=resume(incident, criticite, statut, resultat),
        probable_cause=resultat.diagnostic.cause if resultat is not None else None,
        evidence=tuple(evidence),
        confidence=resultat.diagnostic.confiance if resultat is not None else None,
        human_review_required=False,
        recommended_action=action,
        rag_status=RagStatus.NOT_CONSULTED,
    )
