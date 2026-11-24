"""Contrat ÉVÉNEMENT (Agent 1 -> Agent 2)"""

from enum import StrEnum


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
