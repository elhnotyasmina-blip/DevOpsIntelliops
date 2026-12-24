"""Modèles des règles de classification de l'Agent 2 (diagnostic des cas connus)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ....catalogue.models import IncidentType
from ....contracts.analyse import MOTIF_CODE
from ..filtrage.models import Conditions


class ConditionsClassification(Conditions):
    """Conditions du filtrage, plus les types d'incident où la cause de la règle est vraie."""

    # Comparé au type calculé de l'incident ; None : tous les types.
    incident_types: tuple[IncidentType, ...] | None = Field(default=None, min_length=1)


class Diagnostic(BaseModel):
    """Ce que conclut une règle : cause probable, action proposée, confiance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    cause: str = Field(max_length=1000, pattern=r"\S")
    # Id du catalogue des actions, vérifié au chargement ; None : aucune action proposée.
    action: str | None = Field(default=None, max_length=100, pattern=MOTIF_CODE)
    confiance: float = Field(ge=0, le=1)
    # Pourquoi cette action aide pour ce cas précis ; obligatoire avec une action, sinon absente.
    justification: str | None = Field(default=None, max_length=1000, pattern=r"\S")

    @model_validator(mode="after")
    def justification_avec_action(self) -> "Diagnostic":
        """Une action se justifie ; une justification sans action n'a pas de sens."""
        if (self.action is None) != (self.justification is None):
            raise ValueError("action et justification vont ensemble")
        return self


class RegleClassification(BaseModel):
    """Une règle de classification, telle qu'écrite dans le fichier YAML."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^C-\d{3}$")
    version: int = Field(ge=1)
    si: ConditionsClassification
    alors: Diagnostic
    # D'où vient ce savoir (documentation, runbook, incident passé) : rend la cause défendable.
    source: str = Field(max_length=300, pattern=r"\S")

    @model_validator(mode="after")
    def types_obligatoires_si_action(self) -> "RegleClassification":
        """Une action n'est permise que pour certains types : la règle doit dire lesquels."""
        if self.alors.action is not None and self.si.incident_types is None:
            raise ValueError("une règle qui propose une action doit indiquer incident_types")
        return self


class FichierClassification(BaseModel):
    """Le fichier complet des règles de classification, dans l'ordre d'évaluation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]  # version du FORMAT du fichier
    revision: int = Field(ge=1)  # version du CONTENU : + 1 à chaque modification des règles
    regles: tuple[RegleClassification, ...]

    @model_validator(mode="after")
    def verifier_ids_uniques(self) -> "FichierClassification":
        """Deux règles avec le même id rendraient la trace ambiguë."""
        ids = [regle.id for regle in self.regles]
        doublons = sorted({i for i in ids if ids.count(i) > 1})
        if doublons:
            raise ValueError(f"id de règle en double : {', '.join(doublons)}")
        return self
