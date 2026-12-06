"""Sous-graphe de l'Agent 2 : idempotence, empreinte, puis filtrage, de bout en bout."""

from app.agents.analysis.contexte import ContexteAgent2
from app.agents.analysis.filtrage.models import Decision
from app.agents.analysis.graphe import construire_graphe
from app.contracts.event import Event, Severity

GRAPHE = construire_graphe()


def test_evenement_retenu_passe_par_le_filtrage(evenement: Event, contexte: ContexteAgent2) -> None:
    etat = GRAPHE.invoke({"evenement": evenement}, context=contexte)

    assert etat["deja_traite"] is False
    assert len(etat["empreinte"]) == 64
    assert etat["filtrage"].decision is Decision.RETENIR


def test_doublon_arrete_apres_l_idempotence(evenement: Event, contexte: ContexteAgent2) -> None:
    GRAPHE.invoke({"evenement": evenement}, context=contexte)

    etat = GRAPHE.invoke({"evenement": evenement}, context=contexte)

    assert etat["deja_traite"] is True
    assert "empreinte" not in etat
    assert "filtrage" not in etat


def test_evenement_info_ecarte_avec_sa_regle(evenement: Event, contexte: ContexteAgent2) -> None:
    info = evenement.model_copy(update={"severity": Severity.INFO})

    etat = GRAPHE.invoke({"evenement": info}, context=contexte)

    assert etat["filtrage"].decision is Decision.ECARTER
    assert etat["filtrage"].regle_id == "F-010"
