
"""Normalisation des événements natifs GitLab."""

from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.agents.extraction.adapters.base import (
    CollectionContext,
    EventAdapter,
)
from app.contracts.event import (
    Environment,
    Event,
    EventType,
    Flag,
    Severity,
    Source,
    SourceStatus,
)
from app.contracts.validation import valider_evenement


class GitLabAdapter(EventAdapter):
    """Adapter des événements de pipelines et de jobs GitLab."""

    @property
    def source(self) -> Source:
        return Source.GITLAB

    def normalize(
        self,
        payload: dict[str, Any],
        context: CollectionContext,
    ) -> list[Event]:
        kind = payload.get("object_kind")

        if kind == "pipeline":
            return self._normalize_pipeline(payload, context)

        if kind == "build":
            return self._normalize_job(payload, context)

        raise ValueError("Type d'événement GitLab non pris en charge")

    def _normalize_pipeline(
        self,
        payload: dict[str, Any],
        context: CollectionContext,
    ) -> list[Event]:
        attributes = payload.get("object_attributes")

        if not isinstance(attributes, dict):
            raise ValueError("Attributs du pipeline invalides")

        if not self._is_failed(attributes.get("status")):
            return []

        project_id, component = self._extract_project(payload)
        pipeline_id = self._require_id(attributes.get("id"))

        origin_id = (
            f"gitlab:project:{project_id}:"
            f"pipeline:{pipeline_id}:failed"
        )

        details = {
            "project_id": project_id,
            "pipeline_id": pipeline_id,
            "branch": attributes.get("ref"),
            "commit_sha": attributes.get("sha"),
            "status": "failed",
            "duration": attributes.get("duration"),
        }

        return [
            self._build_event(
                origin_id=origin_id,
                component=component,
                native_timestamp=attributes.get("finished_at"),
                message=f"GitLab pipeline {pipeline_id} failed",
                details=details,
                context=context,
            )
        ]

    def _normalize_job(
        self,
        payload: dict[str, Any],
        context: CollectionContext,
    ) -> list[Event]:
        if not self._is_failed(payload.get("build_status")):
            return []

        project_id, component = self._extract_project(payload)
        job_id = self._require_id(payload.get("build_id"))
        pipeline_id = self._require_id(payload.get("pipeline_id"))
        job_name = payload.get("build_name")

        if not isinstance(job_name, str) or not job_name.strip():
            raise ValueError("Nom du job GitLab invalide")

        origin_id = (
            f"gitlab:project:{project_id}:job:{job_id}:failed"
        )

        details = {
            "project_id": project_id,
            "pipeline_id": pipeline_id,
            "job_id": job_id,
            "job_name": job_name,
            "stage": payload.get("build_stage"),
            "branch": payload.get("ref"),
            "commit_sha": payload.get("sha"),
            "status": "failed",
            "failure_reason": payload.get("build_failure_reason"),
            "duration": payload.get("build_duration"),
        }

        return [
            self._build_event(
                origin_id=origin_id,
                component=component,
                native_timestamp=payload.get("build_finished_at"),
                message=f"GitLab job {job_name} failed",
                details=details,
                context=context,
            )
        ]

    @staticmethod
    def _require_id(value: Any) -> int:
        if type(value) is not int or value <= 0:
            raise ValueError("Identifiant GitLab invalide")
        return value

    @staticmethod
    def _is_failed(status: Any) -> bool:
        valid_statuses = {
            "created",
            "pending",
            "preparing",
            "running",
            "success",
            "failed",
            "canceled",
            "skipped",
            "manual",
            "scheduled",
            "waiting_for_resource",
            "canceling",
        }

        if not isinstance(status, str) or status not in valid_statuses:
            raise ValueError("Statut GitLab invalide")

        return status == "failed"

    def _extract_project(
        self,
        payload: dict[str, Any],
    ) -> tuple[int, str]:
        project = payload.get("project")

        if not isinstance(project, dict):
            project = {}

        project_id = self._require_id(
            project.get("id", payload.get("project_id"))
        )

        component = project.get("name", payload.get("project_name"))

        if not isinstance(component, str) or not component.strip():
            raise ValueError("Nom du projet GitLab invalide")

        return project_id, component

    @staticmethod
    def _parse_timestamp(
        value: Any,
        collected_at: datetime,
    ) -> tuple[datetime, bool]:
        if value is None or value == "":
            return collected_at, True

        if not isinstance(value, str):
            raise ValueError("Date GitLab invalide")

        if value.endswith(" UTC"):
            timestamp = datetime.strptime(
                value,
                "%Y-%m-%d %H:%M:%S UTC",
            ).replace(tzinfo=UTC)
        else:
            timestamp = datetime.fromisoformat(value)

        if timestamp.utcoffset() is None:
            raise ValueError("Date GitLab sans fuseau horaire")

        return timestamp.astimezone(UTC), False

    def _build_event(
        self,
        *,
        origin_id: str,
        component: str,
        native_timestamp: Any,
        message: str,
        details: dict[str, Any],
        context: CollectionContext,
    ) -> Event:
        timestamp, estimated = self._parse_timestamp(
            native_timestamp,
            context.collected_at,
        )

        flags: list[Flag] = []

        if estimated:
            flags.append(Flag.TIMESTAMP_ESTIMATED)

        if context.secret_redacted:
            flags.append(Flag.SECRET_REDACTED)

        return valider_evenement(
            {
                "schema_version": "1.0",
                "id": uuid5(NAMESPACE_URL, f"intelliops:{origin_id}"),
                "origin_id": origin_id,
                "timestamp": timestamp,
                "collected_at": context.collected_at,
                "source": self.source,
                "component": component,
                "environment": Environment.UNKNOWN,
                "event_type": EventType.PIPELINE_FAILURE,
                "severity": Severity.UNKNOWN,
                "message": message,
                "payload": details,
                "log_level": None,
                "source_status": SourceStatus.NEW,
                "flags": flags,
                "raw_ref": context.raw_ref,
                "trace_id": context.trace_id,
            }
        )
