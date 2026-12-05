"""Sélection et validation des champs GitLab autorisés."""

import re
from datetime import UTC, datetime
from typing import Any

ALLOWED_STATUSES = frozenset({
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
})


def safe_id(value: Any) -> int | None:
    """Conserve uniquement les identifiants entiers positifs."""
    if type(value) is int and value > 0:
        return value

    return None


def safe_status(value: Any) -> str:
    """Refuse les statuts inconnus."""
    if isinstance(value, str) and value in ALLOWED_STATUSES:
        return value

    raise ValueError("Invalid GitLab status")


def safe_sha(value: Any) -> str | None:
    """Conserve uniquement les SHA Git valides."""
    if isinstance(value, str) and re.fullmatch(
        r"[a-fA-F0-9]{40}",
        value,
    ):
        return value

    return None


def safe_text(
    value: Any,
    max_length: int = 256,
) -> str | None:
    """Conserve uniquement les chaînes de longueur autorisée."""
    if (
        isinstance(value, str)
        and len(value) <= max_length
        and "\x00" not in value
    ):
        return value

    return None


def safe_date(value: Any) -> str | None:
    """Distingue une date absente d'une date invalide."""
    if value is None or value == "":
        return None

    if not isinstance(value, str) or "\x00" in value:
        raise ValueError("Invalid GitLab timestamp")

    try:
        if value.endswith(" UTC"):
            datetime.strptime(
                value,
                "%Y-%m-%d %H:%M:%S UTC",
            )
        else:
            timestamp = datetime.fromisoformat(value)

            if timestamp.utcoffset() is None:
                raise ValueError("Missing timezone")

            timestamp.astimezone(UTC)

    except (ValueError, OverflowError):
        raise ValueError(
            "Invalid GitLab timestamp",
        ) from None

    return value


def safe_duration(value: Any) -> int | float | None:
    """Conserve uniquement les durées finies et positives ou nulles."""
    if type(value) in (int, float):
        if 0 <= value < float("inf"):
            return value

    return None


def sanitize_gitlab(
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Construit un nouveau document limité aux champs autorisés."""
    kind = payload.get("object_kind")

    if kind not in ("pipeline", "build"):
        raise ValueError("Unsupported GitLab event")

    result: dict[str, Any] = {
        "object_kind": kind,
    }

    # Informations du projet
    project = payload.get("project")

    if isinstance(project, dict):
        selected_project: dict[str, Any] = {}

        if "id" in project:
            selected_project["id"] = safe_id(
                project["id"],
            )

        if "name" in project:
            selected_project["name"] = safe_text(
                project["name"],
                max_length=100,
            )

        result["project"] = selected_project

    # Informations alternatives du projet
    if "project_id" in payload:
        result["project_id"] = safe_id(
            payload["project_id"],
        )

    if "project_name" in payload:
        result["project_name"] = safe_text(
            payload["project_name"],
            max_length=100,
        )

    # Événements de pipeline
    if kind == "pipeline":
        attributes = payload.get("object_attributes")

        if not isinstance(attributes, dict):
            raise ValueError("Missing pipeline attributes")

        status = safe_status(attributes.get("status"))

        selected_attributes: dict[str, Any] = {
            "status": status,
        }

        if status == "failed":
            selected_attributes.update({
                "id": safe_id(attributes.get("id")),
                "ref": safe_text(attributes.get("ref")),
                "sha": safe_sha(attributes.get("sha")),
                "finished_at": safe_date(
                    attributes.get("finished_at"),
                ),
                "duration": safe_duration(
                    attributes.get("duration"),
                ),
            })

        result["object_attributes"] = selected_attributes

    # Événements de job
    if kind == "build":
        status = safe_status(payload.get("build_status"))

        result["build_status"] = status

        if status == "failed":
            result.update({
                "build_id": safe_id(
                    payload.get("build_id"),
                ),
                "pipeline_id": safe_id(
                    payload.get("pipeline_id"),
                ),
                "build_name": safe_text(
                    payload.get("build_name"),
                ),
                "build_stage": safe_text(
                    payload.get("build_stage"),
                ),
                "ref": safe_text(payload.get("ref")),
                "sha": safe_sha(payload.get("sha")),
                "build_finished_at": safe_date(
                    payload.get("build_finished_at"),
                ),
                "build_duration": safe_duration(
                    payload.get("build_duration"),
                ),
                "build_failure_reason": safe_text(
                    payload.get("build_failure_reason"),
                ),
            })

    return result
