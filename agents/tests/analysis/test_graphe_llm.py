"""Sous-graphe de l'Agent 2 avec le LLM : la route LLM mène au nœud analyse_llm (faux LLM)."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import count

import pytest
from langchain_core.messages import AIMessage

from app.agents.analysis.contexte import ContexteAgent2
from app.agents.analysis.graphe import construire_graphe
from app.agents.analysis.llm.outils import LecteurSimule
from app.agents.analysis.llm.service import LLMService
from app.contracts.analyse import AnalysisStatus, Method
from app.contracts.event import Event, EventType

from .llm.faux_llm import FauxModele, ModeleEnPanne, faux_modele

GRAPHE = construire_graphe()
CAUSE = "Le service backend ne répond plus au contrôle de santé."
CONCLUSION = AIMessage(
    json.dumps(
        {
            "cause_probable": CAUSE,
            "preuves": ["Health check failed on backend"],
            "sources": [],
            "action_recommandee": "aucune",
            "justification_action": None,
            "action_hors_catalogue": "Vérifier la mémoire du conteneur backend.",
        }
    )
)


@pytest.fixture
def panne(evenement: Event) -> Event:
    """Aucune règle ne connaît ce cas : la route est LLM (incident CRITICAL)."""
    return evenement.model_copy(
        update={"event_type": EventType.SERVICE_DOWN, "message": "Health check failed on backend"}
    )


def avec_llm(contexte: ContexteAgent2, modele: FauxModele) -> ContexteAgent2:
    llm = LLMService(
        modele,
        contexte.actions,
        LecteurSimule(),
        frozenset(contexte.composants),
        3,
        fournisseur="openai",
        nom_modele="openai/gpt-oss-120b",
        seuil=0.7,
    )
    return replace(contexte, llm=llm)


def test_sans_llm_configure_la_route_llm_s_arrete(panne: Event, contexte: ContexteAgent2) -> None:
    etat = GRAPHE.invoke({"evenement": panne}, context=contexte)

    assert etat["analyse"].analysis_status is AnalysisStatus.PRELIMINARY
    assert "analyse_llm" not in etat


def test_le_llm_produit_la_v2_apres_la_preliminaire(panne: Event, contexte: ContexteAgent2) -> None:
    modele = faux_modele(AIMessage("PRÊT"), CONCLUSION)

    etat = GRAPHE.invoke({"evenement": panne}, context=avec_llm(contexte, modele))

    analyse = etat["analyse_llm"]
    assert (analyse.version, analyse.method) == (2, Method.LLM)
    assert analyse.incident_id == etat["incident_id"]
    assert analyse.probable_cause == CAUSE
    assert analyse.unverified_suggestion == "Vérifier la mémoire du conteneur backend."
    assert analyse.llm_meta is not None
    assert analyse.llm_meta.model == "openai/gpt-oss-120b"


def test_llm_en_panne_analyse_degradee(panne: Event, contexte: ContexteAgent2) -> None:
    contexte_llm = avec_llm(contexte, ModeleEnPanne(messages=iter([])))

    etat = GRAPHE.invoke({"evenement": panne}, context=contexte_llm)

    assert etat["analyse_llm"].analysis_status is AnalysisStatus.DEGRADED
    assert etat["analyse_llm"].human_review_required is True


def test_route_regle_n_appelle_jamais_le_llm(evenement: Event, contexte: ContexteAgent2) -> None:
    contexte_llm = avec_llm(contexte, ModeleEnPanne(messages=iter([])))

    etat = GRAPHE.invoke({"evenement": evenement}, context=contexte_llm)  # scénario A : règle

    assert etat["analyse"].analysis_status is AnalysisStatus.COMPLETE
    assert "analyse_llm" not in etat


def test_chaque_analyse_lit_l_horloge(panne: Event, contexte: ContexteAgent2) -> None:
    """Le contexte vit aussi longtemps que le worker : la v2 ne reprend pas la date de la v1."""
    secondes = count()

    def horloge() -> datetime:  # avance d'une seconde à chaque lecture
        return datetime(2026, 12, 2, 9, 0, tzinfo=UTC) + timedelta(seconds=next(secondes))

    contexte_llm = replace(
        avec_llm(contexte, faux_modele(AIMessage("PRÊT"), CONCLUSION)), horloge=horloge
    )

    etat = GRAPHE.invoke({"evenement": panne}, context=contexte_llm)

    assert etat["analyse_llm"].created_at > etat["analyse"].created_at
