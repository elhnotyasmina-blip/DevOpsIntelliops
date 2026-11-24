"""Contrat ÉVÉNEMENT (Agent 1 -> Agent 2)"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class Source(StrEnum):
    """Sources autorisées"""

    GITLAB = "gitlab"
    JENKINS = "jenkins"
    TRIVY = "trivy"
    SONARQUBE = "sonarqube"
    ZAP = "zap"
    DOCKER = "docker"
    KUBERNETES = "kubernetes"
    PROMETHEUS = "prometheus"
    SYSTEM_LOGS = "system_logs"


class EventType(StrEnum):
    """Types d'événement normalisés par l'Agent 1."""

    PIPELINE_FAILURE = "PIPELINE_FAILURE"
    VULNERABILITY = "VULNERABILITY"
    SERVICE_DOWN = "SERVICE_DOWN"
    CONTAINER_RESTART = "CONTAINER_RESTART"
    RESOURCE_ALERT = "RESOURCE_ALERT"
    AUTH_FAILED = "AUTH_FAILED"
    CODE_QUALITY = "CODE_QUALITY"
    SECURITY_FINDING = "SECURITY_FINDING"
    UNKNOWN = "UNKNOWN"


class Severity(StrEnum):
    """Gravité d'origine normalisée, de la plus faible à la plus forte."""

    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Environment(StrEnum):
    """Environnement concerné par l'événement."""

    PRODUCTION = "production"
    STAGING = "staging"
    DEVELOPMENT = "development"
    TEST = "test"
    UNKNOWN = "unknown"


class Status(StrEnum):
    """État signalé par la source (pas l'état de l'incident)."""

    NEW = "NEW"
    FIRING = "FIRING"
    RESOLVED = "RESOLVED"


class Flag(StrEnum):
    """Marqueurs posés par l'Agent 1 lors de la normalisation."""

    SUSPECTED_INJECTION = "SUSPECTED_INJECTION"
    TRUNCATED = "TRUNCATED"


class Event(BaseModel):
    """Événement normalisé produit par l'Agent 1 et consommé par l'Agent 2."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    schema_version: Literal["1.0"]
    id: UUID
    origin_id: str = Field(max_length=256, pattern=r"^\S+$")
    timestamp: AwareDatetime
    collected_at: AwareDatetime
    source: Source
    component: str
    environment: Environment
    event_type: EventType
    severity: Severity | None = None
    message: str = Field(max_length=4000, pattern=r"\S")
    details: dict[str, Any] = Field(default_factory=dict)
    status: Status
    flags: list[Flag] = Field(default_factory=list)
    raw_ref: str
    trace_id: str

    @field_validator("timestamp", "collected_at")
    @classmethod
    def convertir_en_utc(cls, valeur: datetime) -> datetime:
        """Ramène la date au fuseau UTC : même instant, décalage nul."""
        return valeur.astimezone(UTC)