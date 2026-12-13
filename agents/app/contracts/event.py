"""Contrat ÉVÉNEMENT (Agent 1 -> Agent 2)"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class Source(StrEnum):
    """Sources autorisées"""

    GITLAB = "GITLAB"
    JENKINS = "JENKINS"
    SONARQUBE = "SONARQUBE"
    TRIVY = "TRIVY"
    ZAP = "ZAP"
    DOCKER = "DOCKER"
    KUBERNETES = "KUBERNETES"
    PROMETHEUS = "PROMETHEUS"
    LINUX_LOGS = "LINUX_LOGS"


class EventType(StrEnum):
    """Types d'événement normalisés par l'Agent 1."""

    PIPELINE_FAILURE = "PIPELINE_FAILURE"
    VULNERABILITY = "VULNERABILITY"
    SECURITY_FINDING = "SECURITY_FINDING"
    QUALITY_ISSUE = "QUALITY_ISSUE"
    CONTAINER_FAILURE = "CONTAINER_FAILURE"
    SERVICE_DOWN = "SERVICE_DOWN"
    METRIC_ALERT = "METRIC_ALERT"
    AUTH_FAILED = "AUTH_FAILED"
    LOG = "LOG"
    UNKNOWN = "UNKNOWN"


class Severity(StrEnum):
    """Gravité d'origine normalisée, de la plus faible à la plus forte.

    UNKNOWN : la source ne donne aucune gravité.
    """

    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


class Environment(StrEnum):
    """Environnement concerné par l'événement."""

    DEVELOPMENT = "DEVELOPMENT"
    TEST = "TEST"
    STAGING = "STAGING"
    PRODUCTION = "PRODUCTION"
    UNKNOWN = "UNKNOWN"


class SourceStatus(StrEnum):
    """État signalé par la source (pas l'état de l'incident)."""

    NEW = "NEW"
    FIRING = "FIRING"
    RESOLVED = "RESOLVED"


class Flag(StrEnum):
    """Marqueurs posés par l'Agent 1 lors de la normalisation."""

    SUSPECTED_INJECTION = "SUSPECTED_INJECTION"
    TRUNCATED = "TRUNCATED"
    SECRET_REDACTED = "SECRET_REDACTED"  # noqa: S105
    TIMESTAMP_ESTIMATED = "TIMESTAMP_ESTIMATED"


class Event(BaseModel):
    """Événement normalisé produit par l'Agent 1 et consommé par l'Agent 2."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    schema_version: Literal["1.0"]
    id: UUID
    origin_id: str = Field(max_length=256, pattern=r"^\S+$")
    timestamp: AwareDatetime
    collected_at: AwareDatetime
    source: Source
    component: str = Field(max_length=100, pattern=r"\S")
    environment: Environment
    event_type: EventType
    severity: Severity
    message: str = Field(max_length=4000, pattern=r"\S")
    payload: dict[str, Any] = Field(default_factory=dict)
    log_level: str | None = Field(default=None, max_length=20)
    source_status: SourceStatus
    flags: list[Flag] = Field(default_factory=list)
    raw_ref: str = Field(max_length=255)
    trace_id: str = Field(max_length=100)

    @field_validator("timestamp", "collected_at")
    @classmethod
    def convertir_en_utc(cls, valeur: datetime) -> datetime:
        """Ramène la date au fuseau UTC : même instant, décalage nul."""
        return valeur.astimezone(UTC)
