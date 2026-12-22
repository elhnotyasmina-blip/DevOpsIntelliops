"""Analyse par le LLM : transformer le résultat vérifié en une Analyse du contrat.

Trois issues possibles :
- COMPLETE : une cause appuyée sur des preuves ; la revue humaine est demandée si la
  confiance est sous le seuil ou si l'action exige une approbation ;
- INCOMPLETE : le modèle ne sait pas, ou la limite de tours a été atteinte ; aucune action ;
- DEGRADED : le LLM a échoué (fournisseur, JSON) ; repli sur la règle de la version
  précédente s'il y en a une, sinon aucune cause ; revue humaine obligatoire.
"""

from datetime import datetime

from ...catalogue.models import IncidentType
from ...contracts.analyse import (
    Analyse,
    AnalysisStatus,
    Change,
    Criticality,
    CriticalityReason,
    LlmMeta,
    Method,
    RagSource,
    RagStatus,
    RecommendedAction,
    Stats,
)
from ...contracts.event import Event
from .analyse_regle import MAX_COMPOSANTS, titre
from .correlation import Incident
from .llm.prompt import identifiant_passage
from .llm.service import ResultatLLM
from .llm.verification import PLAFOND_INCOMPLETE
from .rag.recherche import StatutRecherche

LIBELLES_STATUT: dict[AnalysisStatus, str] = {
    AnalysisStatus.COMPLETE: "Analyse par le LLM terminée.",
    AnalysisStatus.INCOMPLETE: "Analyse par le LLM incomplète : vérification humaine nécessaire.",
    AnalysisStatus.DEGRADED: "Analyse par le LLM indisponible : repli sur les règles.",
}


def changements(
    precedente: Analyse, criticite: Criticality, action: RecommendedAction | None
) -> tuple[Change, ...]:
    """Ce qui a changé depuis la version précédente (contrat : obligatoire dès la v2)."""
    avant = precedente.recommended_action
    resultat: list[Change] = []
    if precedente.criticality is not criticite:
        resultat.append(Change.CRITICALITY)
    if (avant.action_id if avant else None) != (action.action_id if action else None):
        resultat.append(Change.ACTION)
    if action is not None and action.requires_approval and not (avant and avant.requires_approval):
        resultat.append(Change.APPROVAL)
    return tuple(resultat)


def sources_rag(resultat: ResultatLLM) -> tuple[RagSource, ...]:
    """Les passages que le LLM a cités (et que le code a vérifiés), avec leur cosinus.

    Jamais tous les passages fournis : le contrat dit « utilisé pour l'analyse ».
    """
    if resultat.diagnostic is None:
        return ()
    par_identifiant = {
        identifiant_passage(rang): passage
        for rang, passage in enumerate(resultat.passages_fournis, start=1)
    }
    return tuple(
        RagSource(
            document=passage.fiche_id,
            document_version=passage.version,
            section=passage.section,
            score=round(passage.score, 4),
        )
        for identifiant in resultat.diagnostic.sources
        if (passage := par_identifiant.get(identifiant)) is not None
    )


def statut_documentation(resultat: ResultatLLM, sources: tuple[RagSource, ...]) -> RagStatus:
    """Ce que la documentation a apporté : cités, trouvés sans être cités, rien, ou panne."""
    if sources:
        return RagStatus.USED
    recherche = resultat.recherche
    if recherche is None:  # le service ne cherche pas : RAG désactivé par la configuration
        return RagStatus.DISABLED
    if recherche.statut is StatutRecherche.DOCUMENTATION_INDISPONIBLE:
        return RagStatus.UNAVAILABLE
    if not resultat.passages_fournis:  # ni la recherche automatique ni l'outil n'ont trouvé
        return RagStatus.NONE_RELEVANT
    return RagStatus.NOT_USED


def construire_analyse_llm(
    *,
    evenement: Event,
    incident: Incident,
    criticite: Criticality,
    raisons: tuple[CriticalityReason, ...],
    type_incident: IncidentType,
    resultat: ResultatLLM,
    precedente: Analyse | None,
    fournisseur: str,
    modele: str,
    seuil: float,
    config_version: int,
    maintenant: datetime,
) -> Analyse:
    """L'analyse du LLM : v1, ou la version suivante si une analyse préliminaire existe."""
    diagnostic = resultat.diagnostic
    meta = LlmMeta(
        provider=fournisseur,
        model=modele,
        attempts=resultat.tentatives,
        failure_cause=resultat.echec,
    )

    action: RecommendedAction | None = None
    if diagnostic is None:
        statut, methode = AnalysisStatus.DEGRADED, Method.RULE
        cause = precedente.probable_cause if precedente else None
        confiance = precedente.confidence if precedente else None
        preuves: tuple[str, ...] = precedente.evidence if precedente else ()
        revue = True
    elif diagnostic.cause is None or resultat.limite_atteinte:
        statut, methode = AnalysisStatus.INCOMPLETE, Method.LLM
        cause, preuves = diagnostic.cause, diagnostic.preuves
        confiance = min(diagnostic.confiance, PLAFOND_INCOMPLETE)  # inachevée : confiance basse
        revue = True
    else:
        statut, methode = AnalysisStatus.COMPLETE, Method.LLM
        cause, confiance, preuves = diagnostic.cause, diagnostic.confiance, diagnostic.preuves
        action = diagnostic.action
        revue = confiance < seuil or (action is not None and action.requires_approval)

    nombre = sum(incident.occurrences.values())
    evenements = "1 événement" if nombre == 1 else f"{nombre} événements"
    resume = (
        f"{evenements} depuis le {incident.first_seen:%Y-%m-%d %H:%M} UTC, criticité {criticite}. "
        f"{LIBELLES_STATUT[statut]}"
    )

    version = precedente.version + 1 if precedente else 1
    sources = sources_rag(resultat)
    return Analyse(
        schema_version="1.1",
        incident_id=incident.id,
        version=version,
        created_at=maintenant,
        trace_id=evenement.trace_id.strip() or str(evenement.id),
        config_version=config_version,
        title=titre(evenement, incident),
        type=type_incident,
        environment=incident.environment,
        components=tuple(sorted(incident.composants))[:MAX_COMPOSANTS],
        event_ids=tuple(incident.event_ids),
        stats=Stats(
            events_count=nombre, first_seen=incident.first_seen, last_seen=incident.last_seen
        ),
        criticality=criticite,
        source_severity=evenement.severity,
        criticality_reasons=raisons,
        analysis_status=statut,
        method=methode,
        summary=resume,
        probable_cause=cause,
        evidence=preuves,
        confidence=confiance,
        human_review_required=revue,
        recommended_action=action,
        rag_sources=sources,
        rag_status=statut_documentation(resultat, sources),
        unverified_suggestion=diagnostic.lacune if diagnostic else None,
        llm_meta=meta,
        changes_from_previous=changements(precedente, criticite, action) if precedente else None,
    )
