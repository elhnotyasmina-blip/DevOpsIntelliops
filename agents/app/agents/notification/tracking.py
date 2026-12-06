"""Suivi de l'évolution des notifications de l'Agent 3."""

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from app.contracts.notification import DeliveryStatus


@dataclass(frozen=True)
class NotificationStatusChange:
    """Représente un changement de statut."""

    notification_id: UUID
    previous_status: DeliveryStatus | None
    new_status: DeliveryStatus
    changed_at: datetime


class NotificationTracker:
    """Historise les changements de statut des notifications."""

    def __init__(self) -> None:
        self._history: dict[UUID, list[NotificationStatusChange]] = {}
        self._current_status: dict[UUID, DeliveryStatus] = {}

    def update_status(
        self,
        notification_id: UUID,
        new_status: DeliveryStatus,
    ) -> NotificationStatusChange:
        """Enregistre un nouveau statut."""

        previous_status = self._current_status.get(notification_id)

        change = NotificationStatusChange(
            notification_id=notification_id,
            previous_status=previous_status,
            new_status=new_status,
            changed_at=datetime.now(timezone.utc),
        )

        self._history.setdefault(notification_id, []).append(change)
        self._current_status[notification_id] = new_status

        return change

    def get_status(self, notification_id: UUID) -> DeliveryStatus | None:
        """Retourne le statut actuel."""

        return self._current_status.get(notification_id)

    def get_history(
        self,
        notification_id: UUID,
    ) -> list[NotificationStatusChange]:
        """Retourne l'historique des changements."""

        return list(self._history.get(notification_id, []))