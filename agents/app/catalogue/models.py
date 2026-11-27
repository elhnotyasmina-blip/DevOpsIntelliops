"""Modèles du catalogue des composants de l'application surveillée."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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


class Catalogue(BaseModel):
    """Le catalogue complet, tel qu'écrit dans components.yaml."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    components: tuple[Component, ...] = Field(min_length=1)