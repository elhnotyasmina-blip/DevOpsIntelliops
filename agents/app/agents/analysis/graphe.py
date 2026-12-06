"""Sous-graphe LangGraph de l'Agent 2. Idempotence, empreinte, puis filtrage."""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Checkpointer

from .contexte import ContexteAgent2
from .empreinte import calculer_empreinte
from .etat import EtatAgent2
from .filtrage.moteur import filtrer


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
    return {"filtrage": filtrer(state["evenement"], contexte.regles, contexte.aujourd_hui)}


def apres_idempotence(etat: EtatAgent2) -> str:
    """Aiguillage : un doublon s'arrête ici, sinon on calcule son empreinte."""
    return END if etat["deja_traite"] else "empreinte"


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
    graphe.add_edge(START, "idempotence")
    graphe.add_conditional_edges("idempotence", apres_idempotence, ["empreinte", END])
    graphe.add_edge("empreinte", "filtrage")
    graphe.add_edge("filtrage", END)
    return graphe.compile(checkpointer=checkpointer)
