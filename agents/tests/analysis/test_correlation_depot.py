"""Corrélation avec le dépôt : le premier événement crée, les suivants comptent ou rattachent."""

from datetime import timedelta
from uuid import uuid4

import pytest

from app.agents.analysis.correlation import (
    MAX_EVENT_IDS,
    Action,
    DepotIncidentsMemoire,
    correler,
)
from app.catalogue.chargement import charger_catalogue
from app.catalogue.graphe import construire_voisins
from app.contracts.event import Event

EMPREINTE = "a" * 64
AUTRE_EMPREINTE = "b" * 64


@pytest.fixture
def voisins() -> dict[str, set[str]]:
    return construire_voisins(charger_catalogue())


@pytest.fixture
def depot() -> DepotIncidentsMemoire:
    return DepotIncidentsMemoire()


def test_premier_evenement_cree_un_incident(
    evenement: Event, depot: DepotIncidentsMemoire, voisins: dict[str, set[str]]
) -> None:
    action, incident = correler(evenement, EMPREINTE, depot, voisins)

    assert action is Action.CREER
    assert incident.composants == {"backend"}
    assert incident.occurrences == {EMPREINTE: 1}
    assert incident.first_seen == incident.last_seen == evenement.timestamp
    assert incident.event_ids == [evenement.id]
    assert depot.ouverts(evenement.environment) == [incident]


def test_meme_empreinte_compte_dans_le_meme_incident(
    evenement: Event, depot: DepotIncidentsMemoire, voisins: dict[str, set[str]]
) -> None:
    _, premier = correler(evenement, EMPREINTE, depot, voisins)
    plus_tard = evenement.model_copy(
        update={"timestamp": evenement.timestamp + timedelta(minutes=5)}
    )

    action, incident = correler(plus_tard, EMPREINTE, depot, voisins)

    assert action is Action.COMPTER
    assert incident.id == premier.id
    assert incident.occurrences == {EMPREINTE: 2}
    assert incident.last_seen == plus_tard.timestamp
    assert incident.event_ids == [evenement.id, plus_tard.id]


def test_composant_lie_rattache_au_meme_incident(
    evenement: Event, depot: DepotIncidentsMemoire, voisins: dict[str, set[str]]
) -> None:
    _, premier = correler(evenement, EMPREINTE, depot, voisins)
    sur_postgres = evenement.model_copy(update={"component": "postgres"})

    action, incident = correler(sur_postgres, AUTRE_EMPREINTE, depot, voisins)

    assert action is Action.RATTACHER
    assert incident.id == premier.id
    assert incident.composants == {"backend", "postgres"}
    assert incident.occurrences == {EMPREINTE: 1, AUTRE_EMPREINTE: 1}


def test_hors_fenetre_cree_un_autre_incident(
    evenement: Event, depot: DepotIncidentsMemoire, voisins: dict[str, set[str]]
) -> None:
    _, premier = correler(evenement, EMPREINTE, depot, voisins)
    bien_plus_tard = evenement.model_copy(
        update={"timestamp": evenement.timestamp + timedelta(hours=1)}
    )

    action, incident = correler(bien_plus_tard, EMPREINTE, depot, voisins)

    assert action is Action.CREER
    assert incident.id != premier.id
    assert len(depot.ouverts(evenement.environment)) == 2


def test_obtenir_rend_l_incident_enregistre(
    evenement: Event, depot: DepotIncidentsMemoire, voisins: dict[str, set[str]]
) -> None:
    _, incident = correler(evenement, EMPREINTE, depot, voisins)

    assert depot.obtenir(incident.id) is incident


def test_garde_seulement_les_derniers_evenements(
    evenement: Event, depot: DepotIncidentsMemoire, voisins: dict[str, set[str]]
) -> None:
    """Au-delà de MAX_EVENT_IDS, le plus ancien sort ; le compteur, lui, compte tout."""
    evenements = [
        evenement.model_copy(
            update={"id": uuid4(), "timestamp": evenement.timestamp + timedelta(minutes=i)}
        )
        for i in range(MAX_EVENT_IDS + 2)
    ]
    for e in evenements:
        _, incident = correler(e, EMPREINTE, depot, voisins)

    assert incident.event_ids == [e.id for e in evenements[-MAX_EVENT_IDS:]]
    assert incident.occurrences == {EMPREINTE: MAX_EVENT_IDS + 2}
