from uuid import uuid4

from app.agents.notification.tracking import NotificationTracker
from app.contracts.notification import DeliveryStatus


def test_first_status_has_no_previous_status():
    tracker = NotificationTracker()
    notification_id = uuid4()

    change = tracker.update_status(notification_id, DeliveryStatus.PENDING)

    assert change.previous_status is None
    assert change.new_status == DeliveryStatus.PENDING


def test_status_transition_is_recorded():
    tracker = NotificationTracker()
    notification_id = uuid4()

    tracker.update_status(notification_id, DeliveryStatus.PENDING)
    change = tracker.update_status(notification_id, DeliveryStatus.SENT)

    assert change.previous_status == DeliveryStatus.PENDING
    assert change.new_status == DeliveryStatus.SENT


def test_current_status_is_updated():
    tracker = NotificationTracker()
    notification_id = uuid4()

    tracker.update_status(notification_id, DeliveryStatus.PENDING)
    tracker.update_status(notification_id, DeliveryStatus.SENT)

    assert tracker.get_status(notification_id) == DeliveryStatus.SENT


def test_history_contains_all_transitions():
    tracker = NotificationTracker()
    notification_id = uuid4()

    tracker.update_status(notification_id, DeliveryStatus.PENDING)
    tracker.update_status(notification_id, DeliveryStatus.RETRYING)
    tracker.update_status(notification_id, DeliveryStatus.SENT)

    history = tracker.get_history(notification_id)

    assert len(history) == 3
    assert history[0].new_status == DeliveryStatus.PENDING
    assert history[1].new_status == DeliveryStatus.RETRYING
    assert history[2].new_status == DeliveryStatus.SENT


def test_history_is_isolated_per_notification():
    tracker = NotificationTracker()
    first_id = uuid4()
    second_id = uuid4()

    tracker.update_status(first_id, DeliveryStatus.SENT)

    assert tracker.get_history(second_id) == []


def test_unknown_notification_has_no_status():
    tracker = NotificationTracker()

    assert tracker.get_status(uuid4()) is None