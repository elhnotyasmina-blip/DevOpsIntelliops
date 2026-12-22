"""Intégration du contrat Analyse avec le Smart Router."""

import json
from typing import Any

import pytest

from app.agents.notification.agent import recevoir_analyse
from app.agents.notification.smart_router import (
    RecipientProfile,
    SmartNotificationRouter,
)
from app.contracts.analyse import Analyse
from app.contracts.schemas import DOSSIER_EXEMPLES


def charger_analyse(nom: str) -> Analyse:
    donnees: dict[str, Any] = json.loads(
        (DOSSIER_EXEMPLES / nom).read_text(encoding="utf-8")
    )
    return recevoir_analyse(donnees)


@pytest.fixture
def router() -> SmartNotificationRouter:
    return SmartNotificationRouter(
        {
            "pipeline": {"ci_cd"},
            "production": {"production"},
            "backend": {"backend"},
        }
    )


@pytest.fixture
def destinataires() -> list[RecipientProfile]:
    return [
        RecipientProfile(
            "technicien-ci",
            frozenset({"ci_cd"}),
        ),
        RecipientProfile(
            "ingenieur-devops",
            frozenset({"ci_cd", "production", "backend"}),
        ),
        RecipientProfile(
            "technicien-reseau",
            frozenset({"network"}),
        ),
    ]


@pytest.mark.parametrize(
    "nom",
    [
        "analyse.v1.preliminary.json",
        "analyse.v2.complete.json",
        "analyse.v2.degraded.json",
    ],
)
def test_routage_analyse_officielle(
    nom: str,
    router: SmartNotificationRouter,
    destinataires: list[RecipientProfile],
) -> None:
    analyse = charger_analyse(nom)

    proposition = router.propose(analyse, destinataires)

    assert proposition.incident_id == str(analyse.incident_id)
    assert len(proposition.candidates) == 2

    premier = proposition.candidates[0]
    second = proposition.candidates[1]

    assert premier.recipient_id == "ingenieur-devops"
    assert premier.score == 100.0
    assert premier.matched_skills == (
        "backend",
        "ci_cd",
        "production",
    )

    assert second.recipient_id == "technicien-ci"
    assert second.score == 33.33

    selection = router.confirm(
        proposition,
        ["ingenieur-devops"],
    )

    assert selection == ("ingenieur-devops",)


def test_aucun_destinataire_compatible(
    router: SmartNotificationRouter,
) -> None:
    analyse = charger_analyse(
        "analyse.v1.preliminary.json"
    )

    proposition = router.propose(
        analyse,
        [
            RecipientProfile(
                "technicien-reseau",
                frozenset({"network"}),
            )
        ],
    )

    assert proposition.candidates == ()

    with pytest.raises(ValueError):
        router.confirm(
            proposition,
            ["technicien-reseau"],
        )


def test_refuser_destinataires_dupliques(
    router: SmartNotificationRouter,
) -> None:
    analyse = charger_analyse(
        "analyse.v1.preliminary.json"
    )

    destinataires = [
        RecipientProfile(
            "technicien-ci",
            frozenset({"ci_cd"}),
        ),
        RecipientProfile(
            "technicien-ci",
            frozenset({"backend"}),
        ),
    ]

    with pytest.raises(ValueError):
        router.propose(analyse, destinataires)


def test_classement_deterministe(
    router: SmartNotificationRouter,
    destinataires: list[RecipientProfile],
) -> None:
    analyse = charger_analyse(
        "analyse.v2.complete.json"
    )

    premiere = router.propose(analyse, destinataires)

    seconde = router.propose(
        analyse,
        list(reversed(destinataires)),
    )

    assert premiere == seconde


def test_routage_ne_modifie_pas_analyse(
    router: SmartNotificationRouter,
    destinataires: list[RecipientProfile],
) -> None:
    analyse = charger_analyse(
        "analyse.v2.complete.json"
    )

    avant = analyse.model_dump(mode="json")

    router.propose(analyse, destinataires)

    assert analyse.model_dump(mode="json") == avant
    assert analyse.recommended_action is not None
    assert analyse.recommended_action.requires_approval is True
