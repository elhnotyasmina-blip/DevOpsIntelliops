"""Gestion de l'escalade des notifications de l'Agent 3."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.contracts.notification import DeliveryStatus


@dataclass(frozen=True)
class EscalationResult:
    """Résultat d'une décision d'escalade."""

    notification_id: UUID
    level: int
    recipient: str | None
    status: DeliveryStatus
    escalated_at: datetime


class NotificationEscalator:
    """Escalade une notification non acquittée."""

    def __init__(
        self,
        responsible: str,
        administrator: str,
        timeout: timedelta = timedelta(minutes=5),
    ) -> None:
        if not responsible.strip() or not administrator.strip():
            raise ValueError("Les destinataires d'escalade sont obligatoires.")

        if timeout.total_seconds() <= 0:
            raise ValueError("Le délai doit être strictement positif.")

        self._recipients = [responsible, administrator]
        self._timeout = timeout
        self._sent_at: dict[UUID, datetime] = {}
        self._levels: dict[UUID, int] = {}
        self._acknowledged: set[UUID] = set()

    def start(
        self,
        notification_id: UUID,
        sent_at: datetime,
    ) -> None:
        """Démarre le suivi du délai d'acquittement."""

        if sent_at.tzinfo is None or sent_at.utcoffset() is None:
            raise ValueError("sent_at doit être une date avec fuseau horaire.")

        self._sent_at[notification_id] = sent_at
        self._levels.setdefault(notification_id, 0)

    def acknowledge(self, notification_id: UUID) -> None:
        """Arrête l'escalade après acquittement."""

        self._acknowledged.add(notification_id)

    def check(
        self,
        notification_id: UUID,
        now: datetime | None = None,
    ) -> EscalationResult | None:
        """Vérifie si une escalade doit être déclenchée."""

        if notification_id in self._acknowledged:
            return None

        sent_at = self._sent_at.get(notification_id)
        if sent_at is None:
            return None

        current_time = now or datetime.now(timezone.utc)

        if current_time.tzinfo is None or current_time.utcoffset() is None:
            raise ValueError("now doit être une date avec fuseau horaire.")

        level = self._levels[notification_id]

        if level >= len(self._recipients):
            return None

        deadline = sent_at + self._timeout * (level + 1)

        if current_time < deadline:
            return None

        self._levels[notification_id] = level + 1

        return EscalationResult(
            notification_id=notification_id,
            level=level + 1,
            recipient=self._recipients[level],
            status=DeliveryStatus.ESCALATED,
            escalated_at=current_time,
        )