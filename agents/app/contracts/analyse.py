"""Contrat ANALYSE (Agent 2 -> Agent 3 et backend)."""

import re
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from ..catalogue.models import MOTIF_ID, IncidentType
from ..catalogue.resolution import COMPOSANT_INCONNU
from .event import Environment, Severity

MOTIF_CODE = r"^[a-z][a-z0-9_]*$"


class Criticality(StrEnum):
    """Criticité d'un incident, de la plus faible à la plus forte (INFO n'existe pas ici)."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

    @property
    def rang(self) -> int:
        """Rang pour comparer : LOW = 1 ... CRITICAL = 4 (même rang que le backend)."""
        return list(Criticality).index(self) + 1

    def au_moins(self, autre: "Criticality") -> bool:
        """Vrai si cette criticité est supérieure ou égale à l'autre."""
        return self.rang >= autre.rang


class AnalysisStatus(StrEnum):
    """État de l'analyse."""

    PRELIMINARY = "PRELIMINARY"
    COMPLETE = "COMPLETE"
    DEGRADED = "DEGRADED"
    INCOMPLETE = "INCOMPLETE"


class Method(StrEnum):
    """Qui a produit l'analyse (mêmes valeurs que l'enum AnalysisMethod du backend)."""

    RULE = "RULE"
    LLM = "LLM"


class Change(StrEnum):
    """Ce qui a changé par rapport à la version précédente."""

    CRITICALITY = "CRITICALITY"
    ACTION = "ACTION"
    APPROVAL = "APPROVAL"


class RagStatus(StrEnum):
    """Ce que la documentation (RAG) a apporté à l'analyse."""

    USED = "USED"  # au moins un passage cité par le LLM (voir rag_sources)
    NOT_USED = "NOT_USED"  # des passages trouvés, aucun cité (ou le LLM a échoué)
    NONE_RELEVANT = "NONE_RELEVANT"  # aucune fiche pertinente : lacune documentaire
    UNAVAILABLE = "UNAVAILABLE"  # RAG en panne : Qdrant, index ou modèle
    DISABLED = "DISABLED"  # RAG désactivé par la configuration : un choix, pas une panne
    NOT_CONSULTED = "NOT_CONSULTED"  # analyse par une règle, sans LLM : pas de recherche


class _Strict(BaseModel):
    """Base des modèles produits par l'Agent 2 : champ inconnu refusé, objet non modifiable."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Stats(_Strict):
    """Chiffres de l'incident au moment de l'analyse."""

    events_count: int = Field(ge=1)
    first_seen: AwareDatetime
    last_seen: AwareDatetime

    @model_validator(mode="after")
    def verifier_ordre(self) -> "Stats":
        if self.last_seen < self.first_seen:
            raise ValueError("last_seen doit être après first_seen")
        return self


class CriticalityReason(_Strict):
    """Un facteur qui a modifié la criticité (code stable, effet en niveaux)."""

    factor: str = Field(max_length=50, pattern=MOTIF_CODE)
    effect: int = Field(ge=-3, le=3)


class RecommendedAction(_Strict):
    """Action proposée, prise dans le catalogue fermé. Proposée ne veut pas dire exécutée."""

    action_id: str = Field(max_length=100, pattern=MOTIF_CODE)
    target: str = Field(max_length=100, pattern=MOTIF_ID)
    justification: str = Field(max_length=1000, pattern=r"\S")
    risk: Criticality
    requires_approval: bool

    @model_validator(mode="after")
    def verifier_approbation(self) -> "RecommendedAction":
        if self.risk.au_moins(Criticality.HIGH) and not self.requires_approval:
            raise ValueError("une action de risque HIGH ou CRITICAL exige une approbation humaine")
        return self


class RagSource(_Strict):
    """Passage de la base de connaissances cité par l'analyse, avec sa pertinence."""

    document: str = Field(max_length=100, pattern=MOTIF_CODE)  # identifiant de la fiche
    document_version: int = Field(ge=1)  # version de la fiche utilisée
    section: str = Field(max_length=50, pattern=r"\S")  # partie de la fiche (ex. Checks)
    score: float = Field(ge=0, le=1)  # similarité cosinus avec la question


class LlmMeta(_Strict):
    """Trace de l'appel au LLM (sans le prompt ni la réponse brute)."""

    provider: str = Field(max_length=50, pattern=MOTIF_CODE)
    model: str = Field(max_length=100, pattern=r"\S")
    attempts: int = Field(ge=1)
    failure_cause: str | None = Field(default=None, max_length=50, pattern=MOTIF_CODE)


class Analyse(_Strict):
    """Analyse versionnée d'un incident : un message complet, jamais modifié après envoi."""

    # Identité et traçabilité
    schema_version: Literal["1.1"]  # 1.1 : rag_status, rag_sources détaillé (fiche, section)
    incident_id: UUID
    version: int = Field(ge=1)
    created_at: AwareDatetime
    trace_id: str = Field(max_length=100, pattern=r"\S")
    config_version: int = Field(ge=1)

    # Incident
    title: str = Field(max_length=200, pattern=r"\S")
    type: IncidentType
    environment: Environment
    components: tuple[str, ...] = Field(min_length=1, max_length=10)
    event_ids: tuple[UUID, ...] = Field(min_length=1, max_length=10)
    stats: Stats

    # Criticité
    criticality: Criticality
    source_severity: Severity
    criticality_reasons: tuple[CriticalityReason, ...] = ()

    # Analyse
    analysis_status: AnalysisStatus
    method: Method
    summary: str = Field(max_length=2000, pattern=r"\S")
    probable_cause: str | None = Field(default=None, max_length=1000)
    evidence: tuple[str, ...] = ()
    confidence: float | None = Field(default=None, ge=0, le=1)
    human_review_required: bool
    recommended_action: RecommendedAction | None = None
    # Idée du LLM hors catalogue : texte à lire, jamais une action (ni approuvable, ni exécutable)
    unverified_suggestion: str | None = Field(default=None, max_length=200)
    rag_sources: tuple[RagSource, ...] = ()
    rag_status: RagStatus
    llm_meta: LlmMeta | None = None
    changes_from_previous: tuple[Change, ...] | None = None

    @field_validator("components")
    @classmethod
    def verifier_composants(cls, composants: tuple[str, ...]) -> tuple[str, ...]:
        for composant in composants:
            if composant != COMPOSANT_INCONNU and re.fullmatch(MOTIF_ID, composant) is None:
                raise ValueError("composant invalide : ni un id du catalogue, ni UNKNOWN")
        return composants

    @model_validator(mode="after")
    def verifier_methode(self) -> "Analyse":
        if self.method is Method.LLM and (self.confidence is None or self.llm_meta is None):
            raise ValueError("une analyse llm exige confidence et llm_meta")
        if (
            self.method is Method.RULE
            and self.llm_meta is not None
            and self.analysis_status not in (AnalysisStatus.DEGRADED, AnalysisStatus.INCOMPLETE)
        ):
            raise ValueError("une analyse rule porte llm_meta seulement si degraded ou incomplete")
        if self.analysis_status is AnalysisStatus.DEGRADED and (
            self.llm_meta is None or self.llm_meta.failure_cause is None
        ):
            raise ValueError("une analyse degraded exige llm_meta avec failure_cause")
        return self

    @model_validator(mode="after")
    def verifier_statut(self) -> "Analyse":
        action = self.recommended_action
        if self.analysis_status is AnalysisStatus.INCOMPLETE and action is not None:
            raise ValueError("une analyse incomplete ne propose aucune action")
        if (
            self.analysis_status in (AnalysisStatus.DEGRADED, AnalysisStatus.INCOMPLETE)
            and not self.human_review_required
        ):
            raise ValueError("une analyse degraded ou incomplete exige une revue humaine")
        if self.analysis_status is AnalysisStatus.PRELIMINARY:
            if self.method is not Method.RULE:
                raise ValueError("une analyse preliminary est faite par règles")
            if self.version != 1:
                raise ValueError("une analyse preliminary est toujours la v1")
            if action is not None and action.requires_approval:
                raise ValueError(
                    "une analyse preliminary ne propose aucune action soumise à approbation"
                )
        return self

    @model_validator(mode="after")
    def verifier_documentation(self) -> "Analyse":
        if (self.rag_status is RagStatus.USED) != bool(self.rag_sources):
            raise ValueError("rag_status USED si et seulement si rag_sources n'est pas vide")
        if (self.rag_status is RagStatus.NOT_CONSULTED) != (self.llm_meta is None):
            raise ValueError("rag_status NOT_CONSULTED si et seulement si aucun LLM n'a été appelé")
        return self

    @model_validator(mode="after")
    def verifier_versions_et_evenements(self) -> "Analyse":
        if self.version == 1 and self.changes_from_previous is not None:
            raise ValueError("une v1 n'a pas de changes_from_previous")
        if self.version > 1 and self.changes_from_previous is None:
            raise ValueError(
                "à partir de la v2, changes_from_previous est obligatoire (liste vide sinon)"
            )
        if len(self.event_ids) > self.stats.events_count:
            raise ValueError("plus d'event_ids que d'événements dans stats")
        return self
