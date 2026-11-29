"""Contrat ANALYSE (Agent 2 -> Agent 3), section 6.5.3 du rapport.
"""
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Criticality(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class UpdateReason(str, Enum):
    OPENED = "OPENED"
    CRITICALITY_RAISED = "CRITICALITY_RAISED"
    ANALYSIS_UPDATED = "ANALYSIS_UPDATED"
    REMINDER = "REMINDER"
    RESOLVED = "RESOLVED"


class AnalysisStatus(str, Enum):
    COMPLETE = "COMPLETE"
    DEGRADED = "DEGRADED"
    INCOMPLETE = "INCOMPLETE"


class IncidentStatus(str, Enum):
    OPEN = "OPEN"
    ACTION_REJECTED = "ACTION_REJECTED"
    ACTION_EXECUTED = "ACTION_EXECUTED"
    ACTION_FAILED = "ACTION_FAILED"
    RESOLVED = "RESOLVED"
    UNCONFIRMED = "UNCONFIRMED"


class RecommendedAction(BaseModel):
    action_type: str
    target: str
    parameters: dict[str, Any] = {}
    risk_level: Criticality
    requires_approval: bool
    justification: str


class Evidence(BaseModel):
    id: str
    text: str


class Stats(BaseModel):
    events_count: int
    occurrences: int
    first_seen: datetime
    last_seen: datetime


class Analysis(BaseModel):
    schema_version: str
    incident_id: str
    version: int = Field(ge=1)
    update_reason: UpdateReason
    analysis_status: AnalysisStatus
    analyzed_by: str  # RULES ou RULES_LLM
    status: IncidentStatus
    title: str
    environment: str
    components: list[str]
    category: str
    event_ids: list[str] = Field(default_factory=list, max_length=10)
    criticality: Criticality
    previous_criticality: Criticality | None = None
    source_severity: str
    criticality_reasons: list[dict[str, str]] = []
    probable_cause: str | None = None  # absente si l'analyse est incomplète
    recommended_actions: list[RecommendedAction] = []
    evidence: list[Evidence] = []
    stats: Stats
    confidence: float = Field(ge=0, le=1)
    human_review_required: bool
    rag_sources: list[dict[str, Any]] = []
    llm_meta: dict[str, Any] | None = None
    trace_id: str
    created_at: datetime