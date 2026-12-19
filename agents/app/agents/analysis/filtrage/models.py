"""Modèles des règles de filtrage de l'Agent 2."""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ....catalogue.models import MOTIF_ID
from ....contracts.event import Environment, EventType, Severity, Source


class Decision(StrEnum):
    """Ce que fait une règle quand elle correspond à un événement."""

    ECARTER = "ECARTER"
    RETENIR = "RETENIR"


class Conditions(BaseModel):
    """Conditions d'une règle : toutes doivent être vraies (ET)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: Source | None = None
    event_type: EventType | None = None
    severity: Severity | None = None
    environment: Environment | None = None
    component: str | None = Field(default=None, max_length=100, pattern=MOTIF_ID)
    message_contient: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def au_moins_une_condition(self) -> "Conditions":
        """Une règle sans condition correspondrait à tous les événements."""
        if all(valeur is None for valeur in self.model_dump().values()):
            raise ValueError("une règle doit avoir au moins une condition")
        return self


class Regle(BaseModel):
    """Une règle de filtrage, telle qu'écrite dans le fichier YAML."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^F-\d{3}$")
    version: int = Field(ge=1)
    si: Conditions
    alors: Decision
    motif: str = Field(max_length=300, pattern=r"\S")
    expire_le: date | None = None


class FichierRegles(BaseModel):
    """Le fichier complet des règles, dans l'ordre d'évaluation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    regles: tuple[Regle, ...]

    @model_validator(mode="after")
    def verifier_ids_uniques(self) -> "FichierRegles":
        """Deux règles avec le même id rendraient la trace ambiguë."""
        ids = [regle.id for regle in self.regles]
        doublons = sorted({i for i in ids if ids.count(i) > 1})
        if doublons:
            raise ValueError(f"id de règle en double : {', '.join(doublons)}")
        return self
