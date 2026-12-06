"""Corrélation : même empreinte = compter, composant lié = rattacher, sinon créer."""

from datetime import timedelta
from uuid import uuid4

import pytest

from app.agents.analysis.correlation import Action, Incident, choisir
from app.catalogue.chargement import charger_catalogue
from app.catalogue.graphe import construire_voisins
from app.contracts.event import Environment, Event

EMPREINTE = "a" * 64
AUTRE_EMPREINTE = "b" * 64


@pytest.fixture
def voisins() -> dict[str, set[str]]:
    return construire_voisins(charger_catalogue())


@pytest.fixture
def incident(evenement: Event) -> Incident:
    """Incident ouvert 10 minutes avant l'événement, sur le backend, en production."""
    debut = evenement.timestamp - timedelta(minutes=10)
    return Incident(
        id=uuid4(),
        environment=evenement.environment,
        composants={"backend"},
        occurrences={EMPREINTE: 3},
        first_seen=debut,
        last_seen=debut,
    )


def test_meme_empreinte_on_compte(
    evenement: Event, incident: Incident, voisins: dict[str, set[str]]
) -> None:
    assert choisir(evenement, EMPREINTE, [incident], voisins) == (Action.COMPTER, incident)


def test_composant_lie_on_rattache(
    evenement: Event, incident: Incident, voisins: dict[str, set[str]]
) -> None:
    sur_postgres = evenement.model_copy(update={"component": "postgres"})

    resultat = choisir(sur_postgres, AUTRE_EMPREINTE, [incident], voisins)

    assert resultat == (Action.RATTACHER, incident)


def test_composant_non_lie_on_cree(
    evenement: Event, incident: Incident, voisins: dict[str, set[str]]
) -> None:
    incident.composants = {"worker"}
    sur_frontend = evenement.model_copy(update={"component": "frontend"})

    assert choisir(sur_frontend, AUTRE_EMPREINTE, [incident], voisins) == (Action.CREER, None)


def test_autre_environnement_on_cree(
    evenement: Event, incident: Incident, voisins: dict[str, set[str]]
) -> None:
    incident.environment = Environment.STAGING

    assert choisir(evenement, EMPREINTE, [incident], voisins) == (Action.CREER, None)


def test_hors_fenetre_on_cree(
    evenement: Event, incident: Incident, voisins: dict[str, set[str]]
) -> None:
    incident.last_seen = evenement.timestamp - timedelta(minutes=31)

    assert choisir(evenement, EMPREINTE, [incident], voisins) == (Action.CREER, None)


def test_incident_trop_ancien_on_cree(
    evenement: Event, incident: Incident, voisins: dict[str, set[str]]
) -> None:
    incident.first_seen = evenement.timestamp - timedelta(hours=25)

    assert choisir(evenement, EMPREINTE, [incident], voisins) == (Action.CREER, None)


def test_composant_inconnu_compte_seulement_par_empreinte(
    evenement: Event, incident: Incident, voisins: dict[str, set[str]]
) -> None:
    inconnu = evenement.model_copy(update={"component": "UNKNOWN"})

    assert choisir(inconnu, EMPREINTE, [incident], voisins) == (Action.COMPTER, incident)
    assert choisir(inconnu, AUTRE_EMPREINTE, [incident], voisins) == (Action.CREER, None)


def test_le_plus_recent_gagne(
    evenement: Event, incident: Incident, voisins: dict[str, set[str]]
) -> None:
    recent = Incident(
        id=uuid4(),
        environment=incident.environment,
        composants={"backend"},
        occurrences={EMPREINTE: 1},
        first_seen=incident.first_seen,
        last_seen=evenement.timestamp - timedelta(minutes=1),
    )

    assert choisir(evenement, EMPREINTE, [incident, recent], voisins) == (Action.COMPTER, recent)
