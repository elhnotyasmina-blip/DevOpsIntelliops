"""Points de reprise du sous-graphe : état relu avec ses types, reprise après une panne."""

from dataclasses import dataclass

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.analysis.classification.moteur import ResultatClassification
from app.agents.analysis.classification.routage import Route
from app.agents.analysis.contexte import ContexteAgent2
from app.agents.analysis.correlation import Action
from app.agents.analysis.filtrage.models import Decision
from app.agents.analysis.filtrage.moteur import ResultatFiltrage
from app.agents.analysis.graphe import construire_graphe
from app.agents.analysis.serialisation import creer_serialiseur
from app.catalogue.models import IncidentType
from app.contracts.analyse import Analyse, AnalysisStatus, Criticality, CriticalityReason
from app.contracts.event import Event


@dataclass
class Intrus:
    """Type absent de la liste autorisée."""

    valeur: int


def fil_de(evenement: Event) -> RunnableConfig:
    """Fil (thread) du test : l'id de l'événement suffit ici.

    En production, le thread_id sera l'id de la ligne d'Inbox (graphe principal).
    """
    return {"configurable": {"thread_id": str(evenement.id)}}


def test_etat_relu_avec_ses_types(evenement: Event, contexte: ContexteAgent2) -> None:
    graphe = construire_graphe(InMemorySaver(serde=creer_serialiseur()))
    graphe.invoke({"evenement": evenement}, fil_de(evenement), context=contexte)

    etat = graphe.get_state(fil_de(evenement)).values

    assert etat["evenement"] == evenement
    assert isinstance(etat["filtrage"], ResultatFiltrage)
    assert etat["correlation"] is Action.CREER
    assert etat["criticite"] is Criticality.CRITICAL
    assert all(isinstance(r, CriticalityReason) for r in etat["raisons_criticite"])
    assert etat["type_incident"] is IncidentType.PIPELINE
    assert isinstance(etat["classification"], ResultatClassification)
    assert etat["route"] is Route.REGLE
    assert isinstance(etat["analyse"], Analyse)
    assert etat["analyse"].analysis_status is AnalysisStatus.COMPLETE


def test_reprise_apres_panne_sans_rejouer_l_idempotence(
    evenement: Event, contexte: ContexteAgent2, monkeypatch: pytest.MonkeyPatch
) -> None:
    graphe = construire_graphe(InMemorySaver(serde=creer_serialiseur()))

    def panne(*args: object) -> None:
        raise RuntimeError("panne simulée")

    monkeypatch.setattr("app.agents.analysis.graphe.filtrer", panne)
    with pytest.raises(RuntimeError):
        graphe.invoke({"evenement": evenement}, fil_de(evenement), context=contexte)
    monkeypatch.undo()

    etat = graphe.invoke(None, fil_de(evenement), context=contexte)

    assert etat["deja_traite"] is False
    assert etat["filtrage"].decision is Decision.RETENIR


def test_type_inconnu_refuse_a_la_relecture() -> None:
    serialiseur = creer_serialiseur()

    relu = serialiseur.loads_typed(serialiseur.dumps_typed(Intrus(valeur=1)))

    assert not isinstance(relu, Intrus)
