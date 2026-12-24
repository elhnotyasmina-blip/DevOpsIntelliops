"""Tests du suivi de la recherche documentaire (compteur Prometheus et journal)."""

import logging
from uuid import uuid4

import pytest
from prometheus_client import REGISTRY

from app.agents.analysis.llm.suivi import noter_recherche
from app.agents.analysis.rag.recherche import Passage, ResultatRecherche, SearchStatus
from app.catalogue.models import IncidentType
from app.contracts.event import Event

TROUVE = ResultatRecherche(
    SearchStatus.FOUND,
    (Passage("conteneur_oom", 1, "Symptoms", "texte", 0.8),),
)
LACUNE = ResultatRecherche(SearchStatus.NONE_RELEVANT)
PANNE = ResultatRecherche(SearchStatus.UNAVAILABLE)


def compteur(type_incident: IncidentType, statut: SearchStatus) -> float:
    valeur = REGISTRY.get_sample_value(
        "intelliops_agent_rag_searches_total",
        {"incident_type": type_incident.value, "status": statut.value},
    )
    assert valeur is not None
    return valeur


def test_toutes_les_combinaisons_existent_des_le_depart() -> None:
    """Un tableau de bord voit 0 au lieu de « aucune donnée »."""
    for type_incident in IncidentType:
        for statut in SearchStatus:
            assert compteur(type_incident, statut) >= 0


def test_valeurs_publiees() -> None:
    """Valeurs lues par les tableaux de bord et les alertes : un changement = prévenir l'équipe."""
    assert [statut.value for statut in SearchStatus] == ["FOUND", "NONE_RELEVANT", "UNAVAILABLE"]


@pytest.mark.parametrize("recherche", [TROUVE, LACUNE, PANNE])
def test_chaque_recherche_est_comptee_par_type_et_statut(
    recherche: ResultatRecherche, evenement: Event
) -> None:
    avant = compteur(IncidentType.PIPELINE, recherche.statut)
    autre_type = compteur(IncidentType.AI, recherche.statut)

    noter_recherche(recherche, IncidentType.PIPELINE, evenement, uuid4())

    assert compteur(IncidentType.PIPELINE, recherche.statut) == avant + 1
    assert compteur(IncidentType.AI, recherche.statut) == autre_type


def test_une_lacune_laisse_une_ligne_de_journal(
    evenement: Event, caplog: pytest.LogCaptureFixture
) -> None:
    incident_id = uuid4()
    caplog.set_level(logging.INFO)

    noter_recherche(LACUNE, IncidentType.PIPELINE, evenement, incident_id)

    assert "lacune documentaire" in caplog.text
    assert str(incident_id) in caplog.text
    assert evenement.component in caplog.text


def test_le_journal_ne_contient_jamais_le_message(
    evenement: Event, caplog: pytest.LogCaptureFixture
) -> None:
    """Le message (même masqué) reste dans l'incident : le journal ne donne que l'identifiant."""
    piege = evenement.model_copy(update={"message": "message confidentiel du client"})
    caplog.set_level(logging.INFO)

    noter_recherche(LACUNE, IncidentType.PIPELINE, piege, uuid4())

    assert "message confidentiel" not in caplog.text


@pytest.mark.parametrize("recherche", [TROUVE, PANNE])
def test_pas_de_ligne_de_lacune_sinon(
    recherche: ResultatRecherche, evenement: Event, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    noter_recherche(recherche, IncidentType.PIPELINE, evenement, uuid4())

    assert "lacune documentaire" not in caplog.text
