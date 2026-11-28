"""Modèles du catalogue des composants de l'application surveillée."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MOTIF_ID = r"^[a-z0-9][a-z0-9-]*$"


class IncidentType(StrEnum):
    """Types d'incident du contrat d'échange (docs/contrat-echange.md)."""

    BACKEND = "backend"
    FRONTEND = "frontend"
    PIPELINE = "pipeline"
    VULNERABILITY = "vulnerability"
    INFRASTRUCTURE = "infrastructure"
    AI = "ai"


class Component(BaseModel):
    """Un composant de l'application surveillée."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(max_length=100, pattern=MOTIF_ID)
    name: str = Field(max_length=200, pattern=r"\S")
    critical: bool
    incident_type: IncidentType
    depends_on: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()

    @field_validator("incident_type")
    @classmethod
    def refuser_type_evenementiel(cls, valeur: IncidentType) -> IncidentType:
        """pipeline et vulnerability viennent du type d'événement, jamais du composant."""
        if valeur in (IncidentType.PIPELINE, IncidentType.VULNERABILITY):
            raise ValueError("un composant ne peut pas avoir le type pipeline ni vulnerability")
        return valeur


class Catalogue(BaseModel):
    """Le catalogue complet, tel qu'écrit dans components.yaml."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    components: tuple[Component, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def verifier_coherence(self) -> "Catalogue":
        """Règles qui portent sur plusieurs composants à la fois."""
        ids = [composant.id for composant in self.components]
        doublons = sorted({i for i in ids if ids.count(i) > 1})
        if doublons:
            raise ValueError(f"id en double : {', '.join(doublons)}")

        connus = set(ids)
        for composant in self.components:
            if composant.id in composant.depends_on:
                raise ValueError(f"{composant.id} dépend de lui-même")
            inconnus = ", ".join(sorted(set(composant.depends_on) - connus))
            if inconnus:
                raise ValueError(f"{composant.id} dépend de composants inconnus : {inconnus}")

        alias = [a for composant in self.components for a in composant.aliases]
        alias_doublons = sorted({a for a in alias if alias.count(a) > 1})
        if alias_doublons:
            raise ValueError(f"alias en double : {', '.join(alias_doublons)}")
        alias_ids = sorted(set(alias) & connus)
        if alias_ids:
            raise ValueError(f"alias identique à un id : {', '.join(alias_ids)}")

        return self