"""Tests de la politique déterministe de routage de l'Agent 3."""

import json
from typing import Any

import pytest

from app.agents.notification.agent import recevoir_analyse
from app.agents.notification.routing_policy import RoutingPolicy
from app.contracts.analyse import Analyse, Criticality
from app.contracts.event import Environment
from app.contracts.notification import Channel
from app.contracts.schemas import DOSSIER_EXEMPLES


@pytest.fixture
def policy() -> RoutingPolicy:
    return RoutingPolicy()


@pytest.fixture
def analyse_data() -> dict[str, Any]:
    fichier = DOSSIER_EXEMPLES / "analyse.v1.preliminary.json"
    return json.loads(fichier.read_text(encoding="utf-8"))


def construire_analyse(
    donnees: dict[str, Any],
    environment: Environment,
    criticality: Criticality,
) -> Analyse:
    return recevoir_analyse(
        {
            **donnees,
            "environment": environment.value,
            "criticality": criticality.value,
        }
    )


@pytest.mark.parametrize(
    ("criticality", "expected"),
    [
        (Criticality.LOW, (Channel.DASHBOARD,)),
        (Criticality.MEDIUM, (Channel.DASHBOARD,)),
        (
            Criticality.HIGH,
            (Channel.DASHBOARD, Channel.EMAIL),
        ),
        (
            Criticality.CRITICAL,
            (Channel.DASHBOARD, Channel.EMAIL, Channel.TEAMS),
        ),
    ],
)
def test_production_routing(
    policy: RoutingPolicy,
    analyse_data: dict[str, Any],
    criticality: Criticality,
    expected: tuple[Channel, ...],
) -> None:
    analyse = construire_analyse(
        analyse_data,
        Environment.PRODUCTION,
        criticality,
    )

    assert policy.select_channels(analyse) == expected


@pytest.mark.parametrize(
    ("criticality", "expected"),
    [
        (Criticality.LOW, (Channel.DASHBOARD,)),
        (Criticality.MEDIUM, (Channel.DASHBOARD,)),
        (
            Criticality.HIGH,
            (Channel.DASHBOARD, Channel.EMAIL),
        ),
        (
            Criticality.CRITICAL,
            (Channel.DASHBOARD, Channel.EMAIL),
        ),
    ],
)
def test_staging_routing(
    policy: RoutingPolicy,
    analyse_data: dict[str, Any],
    criticality: Criticality,
    expected: tuple[Channel, ...],
) -> None:
    analyse = construire_analyse(
        analyse_data,
        Environment.STAGING,
        criticality,
    )

    assert policy.select_channels(analyse) == expected


@pytest.mark.parametrize(
    "environment",
    [
        Environment.DEVELOPMENT,
        Environment.TEST,
        Environment.UNKNOWN,
    ],
)
@pytest.mark.parametrize("criticality", list(Criticality))
def test_restricted_environments(
    policy: RoutingPolicy,
    analyse_data: dict[str, Any],
    environment: Environment,
    criticality: Criticality,
) -> None:
    analyse = construire_analyse(
        analyse_data,
        environment,
        criticality,
    )

    assert policy.select_channels(analyse) == (
        Channel.DASHBOARD,
    )


def test_routing_is_deterministic(
    policy: RoutingPolicy,
    analyse_data: dict[str, Any],
) -> None:
    analyse = recevoir_analyse(analyse_data)

    first = policy.select_channels(analyse)

    for _ in range(10):
        assert policy.select_channels(analyse) == first


def test_routing_does_not_modify_analysis(
    policy: RoutingPolicy,
    analyse_data: dict[str, Any],
) -> None:
    analyse = recevoir_analyse(analyse_data)
    before = analyse.model_dump()

    policy.select_channels(analyse)

    assert analyse.model_dump() == before


def test_approval_notification_includes_dashboard(
    policy: RoutingPolicy,
) -> None:
    fichier = DOSSIER_EXEMPLES / "analyse.v2.complete.json"
    analyse = recevoir_analyse(
        json.loads(fichier.read_text(encoding="utf-8"))
    )

    assert analyse.recommended_action is not None
    assert analyse.recommended_action.requires_approval
    assert Channel.DASHBOARD in policy.select_channels(analyse)


def test_human_review_includes_dashboard(
    policy: RoutingPolicy,
) -> None:
    fichier = DOSSIER_EXEMPLES / "analyse.v2.degraded.json"
    analyse = recevoir_analyse(
        json.loads(fichier.read_text(encoding="utf-8"))
    )

    assert analyse.human_review_required
    assert Channel.DASHBOARD in policy.select_channels(analyse)
