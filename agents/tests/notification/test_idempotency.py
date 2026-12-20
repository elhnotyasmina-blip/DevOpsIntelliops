"""Tests de l'idempotence des notifications de l'Agent 3."""

from uuid import uuid4

from app.agents.notification.idempotency import NotificationIdempotency
from app.contracts.notification import Channel, Notification


def create_notification(**overrides):
    data = {
        "incident_id": uuid4(),
        "incident_version": 1,
        "channel": Channel.EMAIL,
        "recipients": ["service-a"],
        "subject": "Incident détecté",
        "message": "Une anomalie a été détectée.",
        "trace_id": "trace-001",
    }
    data.update(overrides)
    return Notification(**data)


def test_first_notification_is_not_duplicate():
    manager = NotificationIdempotency()
    notification = create_notification()

    assert manager.is_duplicate(notification) is False


def test_register_notification_once():
    manager = NotificationIdempotency()
    notification = create_notification()

    assert manager.register(notification) is True
    assert manager.is_duplicate(notification) is True


def test_duplicate_notification_is_rejected():
    manager = NotificationIdempotency()
    notification = create_notification()

    assert manager.register(notification) is True
    assert manager.register(notification) is False


def test_different_incident_is_not_duplicate():
    manager = NotificationIdempotency()

    first = create_notification()
    second = create_notification()

    assert first.incident_id != second.incident_id
    assert manager.register(first) is True
    assert manager.is_duplicate(second) is False
    assert manager.register(second) is True


def test_different_channel_is_not_duplicate():
    manager = NotificationIdempotency()
    incident_id = uuid4()

    first = create_notification(
        incident_id=incident_id,
        channel=Channel.EMAIL,
    )
    second = create_notification(
        incident_id=incident_id,
        channel=Channel.TEAMS,
    )

    assert manager.register(first) is True
    assert manager.is_duplicate(second) is False
    assert manager.register(second) is True


def test_different_version_is_not_duplicate():
    manager = NotificationIdempotency()
    incident_id = uuid4()

    first = create_notification(
        incident_id=incident_id,
        incident_version=1,
    )
    second = create_notification(
        incident_id=incident_id,
        incident_version=2,
    )

    assert manager.register(first) is True
    assert manager.is_duplicate(second) is False
    assert manager.register(second) is True


def test_different_recipients_are_not_duplicate():
    manager = NotificationIdempotency()
    incident_id = uuid4()

    first = create_notification(
        incident_id=incident_id,
        recipients=["service-a"],
    )
    second = create_notification(
        incident_id=incident_id,
        recipients=["service-b"],
    )

    assert manager.register(first) is True
    assert manager.is_duplicate(second) is False
    assert manager.register(second) is True


def test_recipient_order_does_not_change_idempotency():
    manager = NotificationIdempotency()
    incident_id = uuid4()

    first = create_notification(
        incident_id=incident_id,
        recipients=["service-a", "service-b"],
    )
    second = create_notification(
        incident_id=incident_id,
        recipients=["service-b", "service-a"],
    )

    assert first.idempotency_key == second.idempotency_key
    assert manager.register(first) is True
    assert manager.is_duplicate(second) is True
    assert manager.register(second) is False


def test_different_notification_ids_are_still_duplicate():
    manager = NotificationIdempotency()
    incident_id = uuid4()

    first = create_notification(incident_id=incident_id)
    second = create_notification(incident_id=incident_id)

    assert first.notification_id != second.notification_id
    assert first.idempotency_key == second.idempotency_key
    assert manager.register(first) is True
    assert manager.is_duplicate(second) is True
    assert manager.register(second) is False


def test_message_changes_do_not_change_idempotency():
    manager = NotificationIdempotency()
    incident_id = uuid4()

    first = create_notification(
        incident_id=incident_id,
        message="Premier message",
    )
    second = create_notification(
        incident_id=incident_id,
        message="Message personnalisé",
    )

    assert first.idempotency_key == second.idempotency_key
    assert manager.register(first) is True
    assert manager.is_duplicate(second) is True
    assert manager.register(second) is False