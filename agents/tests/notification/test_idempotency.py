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

    manager.register(first)

    assert manager.is_duplicate(second) is False


def test_different_channel_is_not_duplicate():
    manager = NotificationIdempotency()
    first = create_notification()
    second = create_notification(channel=Channel.TEAMS)

    manager.register(first)

    assert manager.is_duplicate(second) is False


def test_different_version_is_not_duplicate():
    manager = NotificationIdempotency()
    first = create_notification()
    second = create_notification(incident_version=2)

    manager.register(first)

    assert manager.is_duplicate(second) is False
