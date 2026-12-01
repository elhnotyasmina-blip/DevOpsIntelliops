"""Modèles du catalogue fermé des actions recommandables."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..catalogue.models import IncidentType
from ..contracts.analyse import MOTIF_CODE, Criticality


class Effect(StrEnum):
    """Ce que fait l'action sur le système."""

    READ = "READ"
    WRITE = "WRITE"


class ActionCatalogue(BaseModel):
    """Une action du catalogue."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(max_length=100, pattern=MOTIF_CODE)
    description: str = Field(max_length=300, pattern=r"\S")
    effect: Effect
    risk: Criticality
    incident_types: tuple[IncidentType, ...] = Field(min_length=1)

    @property
    def requires_approval(self) -> bool:
        """Une modification exige toujours une approbation humaine."""
        return self.effect is Effect.WRITE

    @model_validator(mode="after")
    def verifier_risque(self) -> "ActionCatalogue":
        if self.effect is Effect.READ and self.risk is not Criticality.LOW:
            raise ValueError("une action en lecture seule est de risque LOW")
        if self.effect is Effect.WRITE and not self.risk.au_moins(Criticality.MEDIUM):
            raise ValueError("une action de modification est au moins de risque MEDIUM")
        return self


class CatalogueActions(BaseModel):
    """Le catalogue complet, tel qu'écrit dans actions.yaml."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    actions: tuple[ActionCatalogue, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def verifier_ids_uniques(self) -> "CatalogueActions":
        ids = [action.id for action in self.actions]
        doublons = sorted({i for i in ids if ids.count(i) > 1})
        if doublons:
            raise ValueError(f"id en double : {', '.join(doublons)}")
        return self

    def trouver(self, action_id: str) -> ActionCatalogue | None:
        """L'action qui porte cet id, ou None si elle n'est pas au catalogue."""
        for action in self.actions:
            if action.id == action_id:
                return action
        return None
