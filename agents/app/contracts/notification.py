# Notification (sortie)
"""Contrat NOTIFICATION (Agent 3 -> backend et historique).

À placer dans : app/contracts/notification.py

Le rapport (figure 6.5) liste : notification_id, channel, recipients,
subject, message, sent_at, delivery_status. Les champs incident_version,
attempts et trace_id sont des ajouts proposés (idempotence, suivi des
3 tentatives, suivi de bout en bout) : à valider avec l'équipe.
"""
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class DeliveryStatus(str, Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    FALLBACK_SENT = "FALLBACK_SENT"
    ACKNOWLEDGED = "ACKNOWLEDGED"


class Notification(BaseModel):
    schema_version: str = "1.0"
    notification_id: str
    incident_id: str
    incident_version: int = Field(ge=1)
    channel: str  # dashboard, email, teams...
    recipients: list[str]
    subject: str
    message: str
    delivery_status: DeliveryStatus = DeliveryStatus.PENDING
    attempts: int = Field(default=0, ge=0)
    sent_at: datetime | None = None
    trace_id: str

    @property
    def idempotency_key(self) -> str:
        """Clé pour ne jamais envoyer deux fois la même notification."""
        return f"{self.incident_id}:{self.incident_version}:{self.channel}"