"""Sous-graphe de l'Agent 2, de bout en bout : de l'idempotence à l'analyse par la règle."""

from app.agents.analysis.classification.routage import Route
from app.agents.analysis.contexte import ContexteAgent2
from app.agents.analysis.correlation import Action
from app.agents.analysis.filtrage.models import Decision
from app.agents.analysis.graphe import construire_graphe
from app.catalogue.models import IncidentType
from app.contracts.analyse import AnalysisStatus, Criticality, Method
from app.contracts.event import Event, EventType, Severity

GRAPHE = construire_graphe()


def test_evenement_retenu_ouvre_un_incident(evenement: Event, contexte: ContexteAgent2) -> None:
    etat = GRAPHE.invoke({"evenement": evenement}, context=contexte)

    assert etat["deja_traite"] is False
    assert len(etat["empreinte"]) == 64
    assert etat["filtrage"].decision is Decision.RETENIR
    assert etat["correlation"] is Action.CREER
    assert "incident_id" in etat
    assert etat["criticite"] is Criticality.CRITICAL  # MEDIUM + production + backend


def test_doublon_arrete_apres_l_idempotence(evenement: Event, contexte: ContexteAgent2) -> None:
    GRAPHE.invoke({"evenement": evenement}, context=contexte)

    etat = GRAPHE.invoke({"evenement": evenement}, context=contexte)

    assert etat["deja_traite"] is True
    assert "empreinte" not in etat
    assert "filtrage" not in etat
    assert "correlation" not in etat


def test_evenement_info_ecarte_avec_sa_regle(evenement: Event, contexte: ContexteAgent2) -> None:
    info = evenement.model_copy(update={"severity": Severity.INFO})

    etat = GRAPHE.invoke({"evenement": info}, context=contexte)

    assert etat["filtrage"].decision is Decision.ECARTER
    assert etat["filtrage"].regle_id == "F-010"
    assert "correlation" not in etat


def test_evenement_lie_rattache_au_meme_incident(
    evenement: Event, contexte: ContexteAgent2
) -> None:
    premier = GRAPHE.invoke({"evenement": evenement}, context=contexte)
    sur_postgres = evenement.model_copy(
        update={"origin_id": "gitlab:pipeline:48214", "component": "postgres"}
    )

    second = GRAPHE.invoke({"evenement": sur_postgres}, context=contexte)

    assert second["correlation"] is Action.RATTACHER
    assert second["incident_id"] == premier["incident_id"]
    assert "analyse" not in second  # mise à jour d'un incident : version 2 pas encore faite


def test_criticite_de_l_incident_ne_redescend_pas(
    evenement: Event, contexte: ContexteAgent2
) -> None:
    GRAPHE.invoke({"evenement": evenement}, context=contexte)
    moins_grave = evenement.model_copy(
        update={"origin_id": "gitlab:pipeline:48215", "severity": Severity.LOW}
    )

    etat = GRAPHE.invoke({"evenement": moins_grave}, context=contexte)

    assert etat["criticite"] is Criticality.CRITICAL
    assert etat["raisons_criticite"][-1].factor == "maintien_incident"


def test_scenario_a_type_pipeline_et_regle_suffisante(
    evenement: Event, contexte: ContexteAgent2
) -> None:
    """Pipeline en échec : type PIPELINE, règle C-002 (0,8), pas besoin du LLM."""
    etat = GRAPHE.invoke({"evenement": evenement}, context=contexte)

    assert etat["type_incident"] is IncidentType.PIPELINE
    assert etat["classification"] is not None
    assert etat["classification"].regle_id == "C-002"
    assert etat["route"] is Route.REGLE


def test_cas_inconnu_va_au_llm(evenement: Event, contexte: ContexteAgent2) -> None:
    """Aucune règle : classification None, route LLM ; le type vient du composant."""
    panne = evenement.model_copy(
        update={"event_type": EventType.SERVICE_DOWN, "message": "Health check failed"}
    )

    etat = GRAPHE.invoke({"evenement": panne}, context=contexte)

    assert etat["type_incident"] is IncidentType.BACKEND
    assert etat["classification"] is None
    assert etat["route"] is Route.LLM


def test_composant_inconnu_type_infrastructure(evenement: Event, contexte: ContexteAgent2) -> None:
    inconnu = evenement.model_copy(
        update={"event_type": EventType.SERVICE_DOWN, "component": "UNKNOWN"}
    )

    etat = GRAPHE.invoke({"evenement": inconnu}, context=contexte)

    assert etat["type_incident"] is IncidentType.INFRASTRUCTURE


def test_scenario_a_analyse_complete_par_la_regle(
    evenement: Event, contexte: ContexteAgent2
) -> None:
    """Règle suffisante : version 1 COMPLETE, action de lecture sur le composant."""
    etat = GRAPHE.invoke({"evenement": evenement}, context=contexte)

    analyse = etat["analyse"]
    assert analyse.incident_id == etat["incident_id"]
    assert (analyse.version, analyse.analysis_status, analyse.method) == (
        1,
        AnalysisStatus.COMPLETE,
        Method.RULE,
    )
    assert analyse.recommended_action is not None
    assert analyse.recommended_action.action_id == "get_job_logs"
    assert analyse.event_ids == (evenement.id,)


def test_cas_inconnu_grave_analyse_preliminaire(evenement: Event, contexte: ContexteAgent2) -> None:
    """Aucune règle, incident CRITICAL : la préliminaire part tout de suite, sans cause."""
    panne = evenement.model_copy(
        update={"event_type": EventType.SERVICE_DOWN, "message": "Health check failed"}
    )

    etat = GRAPHE.invoke({"evenement": panne}, context=contexte)

    assert etat["criticite"] is Criticality.CRITICAL
    assert etat["analyse"].analysis_status is AnalysisStatus.PRELIMINARY
    assert etat["analyse"].probable_cause is None
