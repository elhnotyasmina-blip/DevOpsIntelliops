from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.agents.notification.escalation import NotificationEscalator
from app.contracts.notification import DeliveryStatus


def create_escalator():
    return NotificationEscalator(
        responsible="responsable",
        administrator="administrateur",
        timeout=timedelta(minutes=5),
    )


def test_no_escalation_before_timeout():
    escalator = create_escalator()
    notification_id = uuid4()
    sent_at = datetime.now(UTC)

    escalator.start(notification_id, sent_at)

    result = escalator.check(
        notification_id,
        sent_at + timedelta(minutes=4),
    )

    assert result is None


def test_first_escalation_goes_to_responsible():
    escalator = create_escalator()
    notification_id = uuid4()
    sent_at = datetime.now(UTC)

    escalator.start(notification_id, sent_at)

    result = escalator.check(
        notification_id,
        sent_at + timedelta(minutes=5),
    )

    assert result is not None
    assert result.recipient == "responsable"
    assert result.level == 1
    assert result.status == DeliveryStatus.ESCALATED

def test_second_escalation_goes_to_administrator():
    escalator = create_escalator()
    notification_id = uuid4()
    sent_at = datetime.now(UTC)

    escalator.start(notification_id, sent_at)

    escalator.check(notification_id, sent_at + timedelta(minutes=5))
    result = escalator.check(notification_id, sent_at + timedelta(minutes=10))

    assert result is not None
    assert result.recipient == "administrateur"
    assert result.level == 2


def test_acknowledgement_stops_escalation():
    escalator = create_escalator()
    notification_id = uuid4()
    sent_at = datetime.now(UTC)

    escalator.start(notification_id, sent_at)
    escalator.acknowledge(notification_id)

    result = escalator.check(
        notification_id,
        sent_at + timedelta(minutes=10),
    )

    assert result is None


def test_no_escalation_after_two_levels():
    escalator = create_escalator()
    notification_id = uuid4()
    sent_at = datetime.now(UTC)

    escalator.start(notification_id, sent_at)

    escalator.check(notification_id, sent_at + timedelta(minutes=5))
    escalator.check(notification_id, sent_at + timedelta(minutes=10))

    result = escalator.check(
        notification_id,
        sent_at + timedelta(minutes=15),
    )

    assert result is None


def test_unknown_notification_is_ignored():
    escalator = create_escalator()

    assert escalator.check(uuid4()) is None


def test_naive_sent_at_is_rejected():
    escalator = create_escalator()

    with pytest.raises(ValueError):
        escalator.start(uuid4(), datetime.now())


def test_invalid_timeout_is_rejected():
    with pytest.raises(ValueError):
        NotificationEscalator(
            "responsable",
            "administrateur",
            timeout=timedelta(seconds=0),
        )

def test_empty_escalation_recipient_is_rejected():
    with pytest.raises(ValueError):
        NotificationEscalator(
            responsible=" ",
            administrator="administrateur",
        )

    with pytest.raises(ValueError):
        NotificationEscalator(
            responsible="responsable",
            administrator=" ",
        )


def test_naive_current_time_is_rejected():
    escalator = create_escalator()
    notification_id = uuid4()

    escalator.start(
        notification_id,
        datetime.now(UTC),
    )

    with pytest.raises(ValueError):
        escalator.check(
            notification_id,
            datetime(2026, 1, 1, 12, 0),
        )