"""Contrat de réception des destinataires Laravel (message E)."""

import re
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class Recipient(BaseModel):
    """Destinataire autorisé fourni par Laravel."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: int = Field(gt=0, strict=True)
    email: str = Field(min_length=1, strict=True)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        pattern = r"[^@\s<>,;:\x00-\x1f\x7f]+@[^@\s<>,;:\x00-\x1f\x7f]+"

        if re.fullmatch(pattern, value) is None:
            raise ValueError("Adresse email invalide.")

        return value

class RecipientResponse(BaseModel):
    """Réponse officielle du backend pour un incident."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0"]
    incident_id: UUID
    recipients: tuple[Recipient, ...]

    @model_validator(mode="after")
    def validate_unique_recipients(self) -> "RecipientResponse":
        user_ids = [
            recipient.user_id
            for recipient in self.recipients
        ]

        if len(user_ids) != len(set(user_ids)):
            raise ValueError("Destinataires dupliqués.")

        return self