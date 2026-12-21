"""Contrats techniques de l'Outbox des notifications."""

from enum import StrEnum
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.agents.notification.history_contracts import NotificationHistory


class OutboxStatus(StrEnum):
    """États possibles d'un message dans l'Outbox."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    RETRY = "RETRY"
    REJECTED = "REJECTED"
    BLOCKED = "BLOCKED"


class OutboxErrorCode(StrEnum):
    """Codes d'erreurs techniques sans données sensibles."""

    BACKEND_UNAVAILABLE = "BACKEND_UNAVAILABLE"
    NETWORK_ERROR = "NETWORK_ERROR"
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNEXPECTED_RESPONSE = "UNEXPECTED_RESPONSE"
    AUTH_PROVIDER_ERROR = "AUTH_PROVIDER_ERROR"


class OutboxConflictError(RuntimeError):
    """Même identifiant avec un contenu différent dans l'Outbox."""


class OutboxRecord(BaseModel):
    """Représente un message F enregistré dans l'Outbox."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

    id: UUID

    payload: NotificationHistory = Field(repr=False)

    status: OutboxStatus = OutboxStatus.PENDING

    # Tentatives de transmission à Laravel,
    # indépendantes des tentatives de notification.
    attempts: int = Field(
        default=0,
        ge=0,
        strict=True,
    )

    created_at: AwareDatetime
    available_at: AwareDatetime
    updated_at: AwareDatetime

    locked_until: AwareDatetime | None = None
    lock_token: UUID | None = None

    last_error: OutboxErrorCode | None = None

    last_http_status: int | None = Field(
        default=None,
        ge=100,
        le=599,
        strict=True,
    )

    @model_validator(mode="after")
    def validate_record(self) -> "OutboxRecord":
        """Vérifie la cohérence du message persistant."""

        if self.id != self.payload.id:
            raise ValueError(
                "L'identifiant Outbox doit correspondre au message F."
            )

        if self.updated_at < self.created_at:
            raise ValueError(
                "La date de mise à jour est incohérente."
            )

        if self.status == OutboxStatus.PROCESSING:
            if self.locked_until is None or self.lock_token is None:
                raise ValueError(
                    "Un message PROCESSING exige un verrou complet."
                )

            if self.attempts < 1:
                raise ValueError(
                    "Un message PROCESSING exige une tentative."
                )

        elif (
            self.locked_until is not None
            or self.lock_token is not None
        ):
            raise ValueError(
                "Seul un message PROCESSING peut être verrouillé."
            )

        if self.status == OutboxStatus.PENDING:
            if self.attempts != 0:
                raise ValueError(
                    "Un nouveau message doit avoir zéro tentative."
                )

            if self.last_error is not None:
                raise ValueError(
                    "Un nouveau message ne doit pas contenir d'erreur."
                )

        if self.status in (
            OutboxStatus.RETRY,
            OutboxStatus.REJECTED,
            OutboxStatus.BLOCKED,
        ):
            if self.last_error is None:
                raise ValueError(
                    "Ce statut exige un code d'erreur."
                )

        if (
            self.last_http_status is not None
            and self.last_error is None
        ):
            raise ValueError(
                "Un statut HTTP d'erreur exige un code d'erreur."
            )

        return self


class OutboxEnqueueResult(BaseModel):
    """Résultat de l'enregistrement idempotent d'un message."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    id: UUID
    created: bool = Field(strict=True)