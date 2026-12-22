"""Contrat d'historisation Laravel des notifications (message F)."""

from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class NotificationHistory(BaseModel):
    """Résultat final d'un envoi transmis au backend Laravel."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

    schema_version: Literal["1.0"] = "1.0"

    id: UUID
    trace_id: str = Field(min_length=1, max_length=100)
    incident_id: UUID
    approval_id: UUID | None = None

    user_id: int = Field(gt=0, strict=True)

    channel: Literal["DASHBOARD", "EMAIL", "TEAMS"]

    recipient: str = Field(min_length=1)

    subject: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=5000)

    status: Literal["SENT", "FALLBACK_SENT", "FAILED"]

    attempts: int = Field(ge=0, le=3, strict=True)

    error: str | None = None

    sent_at: AwareDatetime | None = None

    @field_validator(
        "trace_id",
        "recipient",
        "subject",
        "message",
    )
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        """Refuse les champs contenant uniquement des espaces."""

        if not value.strip():
            raise ValueError("Ce champ ne peut pas être vide.")

        return value

    @field_validator("error")
    @classmethod
    def validate_error(cls, value: str | None) -> str | None:
        """Refuse une description d'erreur vide."""

        if value is not None and not value.strip():
            raise ValueError(
                "La description de l'erreur ne peut pas être vide."
            )

        return value

    @model_validator(mode="after")
    def validate_delivery_result(self) -> "NotificationHistory":
        """Vérifie la cohérence du résultat final."""

        if self.status == "FAILED" and self.error is None:
            raise ValueError(
                "Une notification FAILED exige une erreur."
            )

        if self.status in ("SENT", "FALLBACK_SENT"):
            if self.sent_at is None:
                raise ValueError(
                    "Une notification envoyée exige une date d'envoi."
                )

            if self.attempts < 1:
                raise ValueError(
                    "Un envoi réussi exige au moins une tentative."
                )

        return self