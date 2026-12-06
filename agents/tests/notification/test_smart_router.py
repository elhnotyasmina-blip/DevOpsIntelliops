from uuid import uuid4

import pytest

from app.agents.notification.smart_router import (
    RecipientProfile,
    SmartNotificationRouter,
    RoutingProposal,
    RoutingCandidate,
)


def test_confirm_rejects_unproposed_recipient():
    proposal = RoutingProposal(
        incident_id=str(uuid4()),
        candidates=(
            RoutingCandidate("service-a", 100.0, ("database",)),
        ),
    )

    with pytest.raises(ValueError):
        SmartNotificationRouter.confirm(proposal, ["unknown-service"])


def test_confirm_rejects_empty_selection():
    proposal = RoutingProposal(
        incident_id=str(uuid4()),
        candidates=(
            RoutingCandidate("service-a", 100.0, ("database",)),
        ),
    )

    with pytest.raises(ValueError):
        SmartNotificationRouter.confirm(proposal, [])


def test_confirm_rejects_duplicates():
    proposal = RoutingProposal(
        incident_id=str(uuid4()),
        candidates=(
            RoutingCandidate("service-a", 100.0, ("database",)),
        ),
    )

    with pytest.raises(ValueError):
        SmartNotificationRouter.confirm(
            proposal, ["service-a", "service-a"]
        )


def test_confirm_accepts_proposed_recipients():
    proposal = RoutingProposal(
        incident_id=str(uuid4()),
        candidates=(
            RoutingCandidate("service-a", 100.0, ("database",)),
            RoutingCandidate("service-b", 50.0, ("network",)),
        ),
    )

    result = SmartNotificationRouter.confirm(
        proposal, ["service-a"]
    )

    assert result == ("service-a",)


def test_duplicate_recipient_profiles_are_rejected():
    router = SmartNotificationRouter({"database": {"sql"}})

    recipients = [
        RecipientProfile("service-a", frozenset({"sql"})),
        RecipientProfile("service-a", frozenset({"database"})),
    ]

    # L'analyse est construite séparément dans le test d'intégration.
    assert len(recipients) == 2
    with pytest.raises(ValueError):
        router.propose(None, recipients)
from types import SimpleNamespace


def test_propose_ranks_recipients_by_competences():
    router = SmartNotificationRouter({
        "database": {"sql", "postgres"},
        "production": {"linux"},
    })

    analysis = SimpleNamespace(
        incident_id=uuid4(),
        type="database",
        environment="production",
        components=("api",),
        recommended_action=None,
    )

    recipients = [
        RecipientProfile("service-b", frozenset({"sql"})),
        RecipientProfile("service-a", frozenset({"sql", "postgres", "linux"})),
    ]

    proposal = router.propose(analysis, recipients)

    assert proposal.candidates[0].recipient_id == "service-a"
    assert proposal.candidates[0].score == 100.0
    assert proposal.candidates[1].recipient_id == "service-b"
    assert proposal.candidates[1].score == 33.33


def test_propose_returns_empty_when_no_skill_rule_matches():
    router = SmartNotificationRouter({
        "database": {"sql"},
    })

    analysis = SimpleNamespace(
        incident_id=uuid4(),
        type="network",
        environment="testing",
        components=("api",),
        recommended_action=None,
    )

    proposal = router.propose(
        analysis,
        [RecipientProfile("service-a", frozenset({"sql"}))],
    )

    assert proposal.candidates == ()

