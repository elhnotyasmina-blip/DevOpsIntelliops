"""Sous-graphe de l'Agent 2 : idempotence, empreinte, filtrage, corrélation."""

from app.agents.analysis.contexte import ContexteAgent2
from app.agents.analysis.correlation import Action
from app.agents.analysis.filtrage.models import Decision
from app.agents.analysis.graphe import construire_graphe
from app.contracts.event import Event, Severity

GRAPHE = construire_graphe()


def test_evenement_retenu_ouvre_un_incident(evenement: Event, contexte: ContexteAgent2) -> None:
    etat = GRAPHE.invoke({"evenement": evenement}, context=contexte)

    assert etat["deja_traite"] is False
    assert len(etat["empreinte"]) == 64
    assert etat["filtrage"].decision is Decision.RETENIR
    assert etat["correlation"] is Action.CREER
    assert "incident_id" in etat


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
