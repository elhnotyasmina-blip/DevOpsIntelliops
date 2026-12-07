"""Criticité par règles : départ, facteurs, plafond, jamais sous la gravité d'origine."""

from itertools import product

import pytest

from app.agents.analysis.criticite import DEPART, calculer_criticite, maintenir
from app.contracts.analyse import Criticality, CriticalityReason
from app.contracts.event import Environment, Event, Severity


@pytest.fixture
def neutre(evenement: Event) -> Event:
    """Événement MEDIUM en préproduction : aucun facteur ne s'applique."""
    return evenement.model_copy(update={"environment": Environment.STAGING})


@pytest.mark.parametrize(
    ("gravite", "attendu"),
    [
        (Severity.INFO, Criticality.LOW),
        (Severity.LOW, Criticality.LOW),
        (Severity.MEDIUM, Criticality.MEDIUM),
        (Severity.HIGH, Criticality.HIGH),
        (Severity.CRITICAL, Criticality.CRITICAL),
        (Severity.UNKNOWN, Criticality.MEDIUM),
    ],
)
def test_depart_depuis_la_gravite(neutre: Event, gravite: Severity, attendu: Criticality) -> None:
    evenement = neutre.model_copy(update={"severity": gravite})

    assert calculer_criticite(evenement, critique=False, occurrences=1) == (attendu, ())


def test_production_releve_d_un_niveau(evenement: Event) -> None:
    criticite, raisons = calculer_criticite(evenement, critique=False, occurrences=1)

    assert criticite is Criticality.HIGH
    assert raisons == (CriticalityReason(factor="production", effect=1),)


def test_composant_critique_releve_d_un_niveau(neutre: Event) -> None:
    criticite, raisons = calculer_criticite(neutre, critique=True, occurrences=1)

    assert criticite is Criticality.HIGH
    assert raisons == (CriticalityReason(factor="composant_critique", effect=1),)


@pytest.mark.parametrize(
    ("occurrences", "attendu"), [(10, Criticality.MEDIUM), (11, Criticality.HIGH)]
)
def test_persistance_au_dela_du_seuil(
    neutre: Event, occurrences: int, attendu: Criticality
) -> None:
    criticite, _ = calculer_criticite(neutre, critique=False, occurrences=occurrences)

    assert criticite is attendu


def test_exemple_du_rapport(evenement: Event) -> None:
    """Pipeline MEDIUM en production, répété 20 fois : HIGH puis CRITICAL."""
    criticite, raisons = calculer_criticite(evenement, critique=False, occurrences=20)

    assert criticite is Criticality.CRITICAL
    assert [r.factor for r in raisons] == ["production", "persistance"]


def test_kev_toujours_critical(neutre: Event) -> None:
    kev = neutre.model_copy(update={"severity": Severity.LOW, "payload": {"kev": True}})

    criticite, raisons = calculer_criticite(kev, critique=False, occurrences=1)

    assert criticite is Criticality.CRITICAL
    assert raisons == (CriticalityReason(factor="kev", effect=3),)


def test_plafond_explique(evenement: Event) -> None:
    haute = evenement.model_copy(update={"severity": Severity.HIGH})

    criticite, raisons = calculer_criticite(haute, critique=True, occurrences=1)

    assert criticite is Criticality.CRITICAL
    assert raisons[-1] == CriticalityReason(factor="plafond", effect=-1)


@pytest.mark.parametrize(
    ("gravite", "environnement", "critique", "occurrences", "kev"),
    list(product(Severity, Environment, [False, True], [1, 20], [False, True])),
)
def test_toujours_explicable_et_jamais_sous_l_origine(
    evenement: Event,
    gravite: Severity,
    environnement: Environment,
    critique: bool,
    occurrences: int,
    kev: bool,
) -> None:
    cas = evenement.model_copy(
        update={"severity": gravite, "environment": environnement, "payload": {"kev": kev}}
    )

    criticite, raisons = calculer_criticite(cas, critique=critique, occurrences=occurrences)

    assert criticite.rang == DEPART[gravite].rang + sum(r.effect for r in raisons)
    assert criticite.au_moins(DEPART[gravite])


PRODUCTION = (CriticalityReason(factor="production", effect=1),)


def test_premier_evenement_rien_a_maintenir() -> None:
    assert maintenir(Criticality.HIGH, PRODUCTION, None) == (Criticality.HIGH, PRODUCTION)


def test_hausse_acceptee() -> None:
    assert maintenir(Criticality.HIGH, PRODUCTION, Criticality.MEDIUM) == (
        Criticality.HIGH,
        PRODUCTION,
    )


def test_baisse_refusee_avec_sa_raison() -> None:
    criticite, raisons = maintenir(Criticality.MEDIUM, PRODUCTION, Criticality.CRITICAL)

    assert criticite is Criticality.CRITICAL
    assert raisons[-1] == CriticalityReason(factor="maintien_incident", effect=2)
