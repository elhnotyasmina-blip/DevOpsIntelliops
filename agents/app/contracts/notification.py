
"""Contrat NOTIFICATION (Agent 3 -> backend et historique)."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class Channel(StrEnum):
    """Canaux de notification disponibles."""

    DASHBOARD = "dashboard"
    EMAIL = "email"
    TEAMS = "teams"


class DeliveryStatus(StrEnum):
    """États possibles d'une notification."""

    PENDING = "PENDING"
    SENT = "SENT"
    RETRYING = "RETRYING"
    FAILED = "FAILED"
    FALLBACK_SENT = "FALLBACK_SENT"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    ESCALATED = "ESCALATED"


class Notification(BaseModel):
    """Notification produite par l'Agent 3."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = "1.0"

    notification_id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    incident_version: int = Field(ge=1)

    channel: Channel
    recipients: list[str] = Field(min_length=1)

    subject: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=5000)

    delivery_status: DeliveryStatus = DeliveryStatus.PENDING

    attempts: int = Field(default=0, ge=0, le=3)

    sent_at: AwareDatetime | None = None
    trace_id: str = Field(min_length=1, max_length=100)

    @field_validator("recipients")
    @classmethod
    def verifier_destinataires(cls, recipients: list[str]) -> list[str]:
        cleaned = [recipient.strip() for recipient in recipients]

        if any(not recipient for recipient in cleaned):
            raise ValueError("Un destinataire ne peut pas être vide.")

        if len(cleaned) != len(set(cleaned)):
            raise ValueError("Les destinataires ne doivent pas être dupliqués.")

        return cleaned

    @field_validator("subject", "message", "trace_id")
    @classmethod
    def verifier_texte_non_vide(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Ce champ ne peut pas être vide.")
        return value

    @property
    def idempotency_key(self) -> str:
        """Identifie une notification pour éviter les doublons."""
        return (
            f"{self.incident_id}:"
            f"{self.incident_version}:"
            f"{self.channel}:"
            f"{','.join(sorted(self.recipients))}"
        )
