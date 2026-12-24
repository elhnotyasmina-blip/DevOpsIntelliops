"""Sous-graphe LangGraph de l'Agent 2.

Idempotence, empreinte, filtrage, corrélation, criticité, type d'incident, classification,
analyse par la règle, puis analyse par le LLM quand les règles ne suffisent pas.
"""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Checkpointer

from .analyse_llm import construire_analyse_llm
from .analyse_regle import construire_analyse_regle
from .classification.moteur import classifier
from .classification.routage import Route, choisir_route
from .contexte import ContexteAgent2
from .correlation import Action, correler
from .criticite import calculer_criticite, maintenir
from .empreinte import calculer_empreinte
from .etat import EtatAgent2
from .filtrage.models import Decision
from .filtrage.moteur import filtrer
from .type_incident import determiner_type


def noeud_idempotence(state: EtatAgent2, *, runtime: Runtime[ContexteAgent2]) -> dict[str, Any]:
    """Enregistre l'origin_id. Un événement déjà vu est marqué comme déjà traité."""
    nouveau = runtime.context.deja_vus.marquer(state["evenement"].origin_id)
    return {"deja_traite": not nouveau}


def noeud_empreinte(state: EtatAgent2) -> dict[str, Any]:
    """Calcule l'empreinte : même problème, même empreinte."""
    return {"empreinte": calculer_empreinte(state["evenement"])}


def noeud_filtrage(state: EtatAgent2, *, runtime: Runtime[ContexteAgent2]) -> dict[str, Any]:
    """Applique les règles de filtrage et garde la trace de la décision."""
    contexte = runtime.context
    return {"filtrage": filtrer(state["evenement"], contexte.regles, contexte.horloge().date())}


def noeud_correlation(state: EtatAgent2, *, runtime: Runtime[ContexteAgent2]) -> dict[str, Any]:
    """Compte, rattache à un incident ouvert, ou crée un incident."""
    contexte = runtime.context
    action, incident = correler(
        state["evenement"], state["empreinte"], contexte.incidents, contexte.voisins
    )
    return {"correlation": action, "incident_id": incident.id}


def noeud_criticite(state: EtatAgent2, *, runtime: Runtime[ContexteAgent2]) -> dict[str, Any]:
    """Criticité de l'événement, jamais sous celle de son incident ouvert."""
    contexte = runtime.context
    evenement = state["evenement"]
    incident = contexte.incidents.obtenir(state["incident_id"])
    criticite, raisons = calculer_criticite(
        evenement,
        critique=evenement.component in contexte.critiques,
        occurrences=incident.occurrences[state["empreinte"]],
    )
    criticite, raisons = maintenir(criticite, raisons, incident.criticite)
    incident.criticite = criticite
    contexte.incidents.enregistrer(incident)
    return {"criticite": criticite, "raisons_criticite": raisons}


def noeud_type_incident(state: EtatAgent2, *, runtime: Runtime[ContexteAgent2]) -> dict[str, Any]:
    """Domaine de l'incident : type d'événement, sinon composant, sinon INFRASTRUCTURE."""
    evenement = state["evenement"]
    composant = runtime.context.composants.get(evenement.component)
    return {"type_incident": determiner_type(evenement.event_type, composant)}


def noeud_classification(state: EtatAgent2, *, runtime: Runtime[ContexteAgent2]) -> dict[str, Any]:
    """Cas connu ? Diagnostic de la première règle, puis route : règle seule ou RAG + LLM."""
    resultat = classifier(
        state["evenement"], state["type_incident"], runtime.context.classification
    )
    return {"classification": resultat, "route": choisir_route(resultat)}


def noeud_analyse_regle(state: EtatAgent2, *, runtime: Runtime[ContexteAgent2]) -> dict[str, Any]:
    """Version 1 par la règle (COMPLETE ou PRELIMINARY), sinon rien : on attend le LLM."""
    contexte = runtime.context
    analyse = construire_analyse_regle(
        evenement=state["evenement"],
        incident=contexte.incidents.obtenir(state["incident_id"]),
        criticite=state["criticite"],
        raisons=state["raisons_criticite"],
        type_incident=state["type_incident"],
        resultat=state["classification"],
        route=state["route"],
        actions=contexte.actions,
        cibles_connues=frozenset(contexte.composants),
        config_version=contexte.classification.revision,
        maintenant=contexte.horloge(),
    )
    return {} if analyse is None else {"analyse": analyse}


def noeud_analyse_llm(state: EtatAgent2, *, runtime: Runtime[ContexteAgent2]) -> dict[str, Any]:
    """Analyse par le LLM (v1, ou v2 après une préliminaire). Sans LLM configuré : rien."""
    contexte = runtime.context
    if contexte.llm is None:
        return {}
    incident = contexte.incidents.obtenir(state["incident_id"])
    resultat = contexte.llm.analyser(
        state["evenement"],
        incident,
        state["type_incident"],
        state["criticite"],
        state["raisons_criticite"],
    )
    analyse = construire_analyse_llm(
        evenement=state["evenement"],
        incident=incident,
        criticite=state["criticite"],
        raisons=state["raisons_criticite"],
        type_incident=state["type_incident"],
        resultat=resultat,
        precedente=state.get("analyse"),
        fournisseur=contexte.llm.fournisseur,
        modele=contexte.llm.nom_modele,
        seuil=contexte.llm.seuil,
        config_version=contexte.classification.revision,
        maintenant=contexte.horloge(),
    )
    return {"analyse_llm": analyse}


def apres_idempotence(etat: EtatAgent2) -> str:
    """Aiguillage : un doublon s'arrête ici, sinon on calcule son empreinte."""
    return END if etat["deja_traite"] else "empreinte"


def apres_filtrage(etat: EtatAgent2) -> str:
    """Aiguillage : un événement écarté s'arrête ici, sinon on le corrèle."""
    return END if etat["filtrage"].decision is Decision.ECARTER else "correlation"


def apres_classification(etat: EtatAgent2) -> str:
    """Aiguillage : un nouvel incident reçoit sa version 1 ; une mise à jour attend (v2 à venir)."""
    return "analyse_regle" if etat["correlation"] is Action.CREER else END


def apres_analyse_regle(etat: EtatAgent2) -> str:
    """Aiguillage : les règles ne suffisent pas, le LLM prend le relais."""
    return "analyse_llm" if etat["route"] is Route.LLM else END


def construire_graphe(
    checkpointer: Checkpointer = None,
) -> CompiledStateGraph[EtatAgent2, ContexteAgent2, EtatAgent2, EtatAgent2]:
    """Assemble et compile le sous-graphe de l'Agent 2.

    Sans checkpointer, il hérite de celui du graphe principal dont il est un nœud.
    """
    graphe = StateGraph(EtatAgent2, context_schema=ContexteAgent2)
    graphe.add_node("idempotence", noeud_idempotence)
    graphe.add_node("empreinte", noeud_empreinte)
    graphe.add_node("filtrage", noeud_filtrage)
    graphe.add_node("correlation", noeud_correlation)
    graphe.add_node("criticite", noeud_criticite)
    graphe.add_node("type_incident", noeud_type_incident)
    graphe.add_node("classification", noeud_classification)
    graphe.add_node("analyse_regle", noeud_analyse_regle)
    graphe.add_node("analyse_llm", noeud_analyse_llm)
    graphe.add_edge(START, "idempotence")
    graphe.add_conditional_edges("idempotence", apres_idempotence, ["empreinte", END])
    graphe.add_edge("empreinte", "filtrage")
    graphe.add_conditional_edges("filtrage", apres_filtrage, ["correlation", END])
    graphe.add_edge("correlation", "criticite")
    graphe.add_edge("criticite", "type_incident")
    graphe.add_edge("type_incident", "classification")
    graphe.add_conditional_edges("classification", apres_classification, ["analyse_regle", END])
    graphe.add_conditional_edges("analyse_regle", apres_analyse_regle, ["analyse_llm", END])
    graphe.add_edge("analyse_llm", END)
    return graphe.compile(checkpointer=checkpointer)
